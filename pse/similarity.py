"""Exact same-role KNN with frozen Phase 2 weights, filters and explanations."""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from itertools import combinations
import json
import math
from pathlib import Path
from types import MappingProxyType
import unicodedata

from .source import REVISION, PARTITIONS, digest
from .style import PERFORMANCE, ROLE_GROUPS, transformed, apply_scaler

VERSION = "0.3.0"
PROFILE_KEY = ("tournament", "team_id", "player_id", "role")
PHASE2_OUTPUTS = ("style_spec.json", "style_vectors.json", "performance_context.csv")


def number(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not a numeric feature")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Nonfinite numeric feature")
    return result


def folded(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))


@dataclass(frozen=True, order=True)
class ProfileKey:
    tournament: str
    team_id: int
    player_id: int
    role: str

    def as_dict(self):
        return {k: getattr(self,k) for k in PROFILE_KEY}


@dataclass(frozen=True)
class Profile:
    key: ProfileKey
    player: str
    team: str
    minutes: float
    matches_with_role: int
    raw: tuple[float, ...]
    normalized: tuple[float, ...]

    def metadata(self):
        return {**self.key.as_dict(),"player":self.player,"team":self.team,
                "minutes":self.minutes,"matches_with_role":self.matches_with_role}


@dataclass(frozen=True)
class Feature:
    name: str
    group: str
    weight: float
    transform: str
    clip_low: float
    clip_high: float
    center: float
    scale_iqr: float

    def scaler(self):
        return {"transform":self.transform,"clip_low":self.clip_low,"clip_high":self.clip_high,
                "center":self.center,"scale_iqr":self.scale_iqr}

    def from_raw(self,value):
        return apply_scaler(value,self.scaler())

    def is_clipped(self,value):
        x=transformed(value,self.transform)
        return x<self.clip_low or x>self.clip_high


@dataclass(frozen=True)
class RoleSpec:
    role: str
    features: tuple[Feature, ...]
    reference_profiles: int


@dataclass(frozen=True)
class CandidateFilters:
    tournaments: tuple[str, ...] = ()
    team_ids: tuple[int, ...] = ()
    min_minutes: float = 270.0
    distinct_players: bool = True

    def __post_init__(self):
        if any(t not in PARTITIONS for t in self.tournaments):
            raise ValueError("Unknown candidate tournament")
        if any(isinstance(t,bool) or not isinstance(t,int) or t<=0 for t in self.team_ids):
            raise ValueError("Invalid candidate team ID")
        if isinstance(self.min_minutes,bool) or not math.isfinite(self.min_minutes) or self.min_minutes<0:
            raise ValueError("Candidate minimum minutes must be finite and nonnegative")
        if not isinstance(self.distinct_players,bool):
            raise ValueError("distinct_players must be boolean")

    def accepts(self,profile):
        return ((not self.tournaments or profile.key.tournament in self.tournaments)
                and (not self.team_ids or profile.key.team_id in self.team_ids)
                and profile.minutes>=self.min_minutes)


def squared_distance(a,b,spec):
    if a.key.role!=b.key.role or a.key.role!=spec.role:
        raise ValueError("Cross-role comparison is undefined")
    if len(a.normalized)!=len(b.normalized) or len(a.normalized)!=len(spec.features):
        raise ValueError("Vector dimension mismatch")
    return math.fsum(f.weight*(x-y)**2 for f,x,y in zip(spec.features,a.normalized,b.normalized))


def closeness_percentile(distance,reference):
    """Empirical role-relative midrank of closeness, not probability."""
    if not reference or not math.isfinite(distance) or distance<0:
        raise ValueError("Invalid calibration input")
    left,right=bisect_left(reference,distance),bisect_right(reference,distance)
    return 100*(len(reference)-right+(right-left)/2)/len(reference)


def explain(a,b,spec,d2):
    entries=[]
    groups=defaultdict(list)
    for i,f in enumerate(spec.features):
        delta=b.normalized[i]-a.normalized[i]
        contribution=f.weight*delta**2
        item={"feature":f.name,"group":f.group,"weight":f.weight,
              "query_raw":a.raw[i],"candidate_raw":b.raw[i],
              "query_z":a.normalized[i],"candidate_z":b.normalized[i],
              "candidate_minus_query_z":delta,"abs_z_difference":abs(delta),
              "query_clipped":f.is_clipped(a.raw[i]),"candidate_clipped":f.is_clipped(b.raw[i]),
              "squared_contribution":contribution,
              "difference_share_pct":100*contribution/d2 if d2>0 else None}
        entries.append(item)
        groups[f.group].append(contribution)
    group_details=[{"group":g,"squared_contribution":math.fsum(v),
                    "difference_share_pct":100*math.fsum(v)/d2 if d2>0 else None}
                   for g,v in groups.items()]
    return {"features":entries,"groups":group_details,
            "closest_features":[x["feature"] for x in sorted(entries,key=lambda x:(x["abs_z_difference"],x["feature"]))[:3]],
            "largest_gap_features":[x["feature"] for x in sorted(entries,key=lambda x:(-x["squared_contribution"],x["feature"])) if x["squared_contribution"]>0][:3]}


class SimilarityEngine:
    """Immutable in-memory index; exact scan is appropriate for 305 profiles."""
    def __init__(self,specs,profiles,context=None,source_hashes=None):
        self.specs=MappingProxyType(dict(specs))
        rows=sorted(profiles,key=lambda p:p.key)
        if len({p.key for p in rows})!=len(rows):
            raise ValueError("Duplicate profile key")
        self.profiles=tuple(rows)
        self.by_key=MappingProxyType({p.key:p for p in rows})
        by_role=defaultdict(list)
        for p in rows:
            if p.key.role not in specs:
                raise ValueError("Profile lacks role specification")
            by_role[p.key.role].append(p)
        if set(by_role)!=set(specs):
            raise ValueError("Role specifications and profiles disagree")
        self.by_role=MappingProxyType({r:tuple(v) for r,v in by_role.items()})
        references={}
        for role,spec in specs.items():
            cohort=self.by_role[role]
            if len(cohort)!=spec.reference_profiles:
                raise ValueError("Reference profile count mismatch")
            references[role]=tuple(sorted(
                math.sqrt(squared_distance(a,b,spec))
                for a,b in combinations(cohort,2) if a.key.player_id!=b.key.player_id))
            if not references[role]:
                raise ValueError("No distinct player pairs in reference role")
        self.references=MappingProxyType(references)
        self.context=MappingProxyType({k:MappingProxyType(dict(v)) for k,v in (context or {}).items()})
        self.source_hashes=MappingProxyType(dict(source_hashes or {}))

    @classmethod
    def load(cls,phase2:Path):
        """Refuse an incomplete, tampered or internally inconsistent Phase 2 store."""
        phase2=Path(phase2)
        r=json.loads((phase2/"quality_report.json").read_text(encoding="utf-8"))
        if (r["status"]!="PASS" or r["version"]!="0.2.0" or r["source_revision"]!=REVISION
                or not r["checks"] or not all(v is True for v in r["checks"].values())
                or r["passed_checks"]!=r["total_checks"] or r["total_checks"]!=len(r["checks"])):
            raise ValueError("Phase 2 quality gate or revision mismatch")
        hashes={}
        for name in PHASE2_OUTPUTS:
            p=phase2/name
            hashes[name]=digest(p)
            a=r["artifacts"][name]
            if hashes[name]!=a["sha256"] or p.stat().st_size!=a["bytes"]:
                raise ValueError(f"Phase 2 artifact hash/size mismatch: {name}")
        spec=json.loads((phase2/"style_spec.json").read_text(encoding="utf-8"))
        vec=json.loads((phase2/"style_vectors.json").read_text(encoding="utf-8"))
        if vec["version"]!="0.2.0" or spec["version"]!="0.2.0" or vec["spec_sha256"]!=hashes["style_spec.json"]:
            raise ValueError("Vector/specification binding mismatch")
        if (spec["source_revision"]!=REVISION or spec["key"]!=list(PROFILE_KEY)
                or spec["phase1_features_sha256"]!=r["phase1_artifacts"]["player_tournament_role.csv"]["sha256"]
                or spec["roles"]!=r["role_specs"] or set(spec["roles"])!=set(ROLE_GROUPS)):
            raise ValueError("Role specification provenance mismatch")
        if set(spec["performance_context_fields"])!=set(PERFORMANCE):
            raise ValueError("Unexpected performance context fields")
        specs={}
        for role,s in sorted(spec["roles"].items()):
            if s["role"]!=role:
                raise ValueError("Role label mismatch")
            allowed={f:g for g,fs in ROLE_GROUPS[role].items() for f in fs}
            fs=[]
            for f in s["features"]:
                if f["name"] not in allowed or f["group"]!=allowed[f["name"]] or f["name"] in PERFORMANCE:
                    raise ValueError("Unexpected style feature / group")
                n={k:number(f[k]) for k in ("weight","clip_low","clip_high","center","scale_iqr")}
                x=Feature(f["name"],f["group"],n["weight"],f["transform"],n["clip_low"],n["clip_high"],n["center"],n["scale_iqr"])
                expected_transform="share" if f["name"] in spec["shares"] else "log1p"
                if (x.transform!=expected_transform or x.weight<=0 or x.scale_iqr<=0
                        or not 0<=x.clip_low<x.clip_high or not x.clip_low<=x.center<=x.clip_high
                        or (x.transform=="share" and x.clip_high>1)):
                    raise ValueError("Invalid frozen scaler or weight")
                fs.append(x)
            group_weights=defaultdict(float)
            for f in fs:
                group_weights[f.group]+=f.weight
            if (not fs or len({f.name for f in fs})!=len(fs)
                    or len(group_weights)<3 or not math.isclose(math.fsum(f.weight for f in fs),1,abs_tol=1e-12)
                    or not all(math.isclose(w,1/len(group_weights),abs_tol=1e-12) for w in group_weights.values())):
                raise ValueError("Frozen weights fail group balance")
            specs[role]=RoleSpec(role,tuple(fs),int(s["reference_profiles"]))
        rows=[]
        for v in vec["profiles"]:
            k=ProfileKey(v["tournament"],int(v["team_id"]),int(v["player_id"]),v["role"])
            if k.tournament not in PARTITIONS or k.role not in specs or min(k.team_id,k.player_id)<=0:
                raise ValueError("Invalid profile identity")
            minutes=number(v["minutes"])
            matches=int(v["matches_with_role"])
            if minutes<270 or matches<3:
                raise ValueError("Ineligible profile in Phase 2")
            raw=tuple(number(x) for x in v["raw"])
            z=tuple(number(x) for x in v["normalized"])
            fs=specs[k.role].features
            if len(raw)!=len(z) or len(raw)!=len(fs):
                raise ValueError("Invalid profile dimension")
            if not all(math.isclose(f.from_raw(x),y,abs_tol=1e-10,rel_tol=1e-10) for f,x,y in zip(fs,raw,z)):
                raise ValueError("Normalized vector does not match frozen scaler")
            rows.append(Profile(k,v["player"],v["team"],minutes,matches,raw,z))
        if (len(rows)!=r["profiles"] or len({p.key.player_id for p in rows})!=r["unique_player_ids"]):
            raise ValueError("Reference population mismatch")
        lookup={p.key:p for p in rows}
        if len(lookup)!=len(rows):
            raise ValueError("Duplicate vector key")
        context={}
        with (phase2/"performance_context.csv").open(newline="",encoding="utf-8") as f:
            for c in csv.DictReader(f):
                k=ProfileKey(c["tournament"],int(c["team_id"]),int(c["player_id"]),c["role"])
                if k not in lookup or k in context:
                    raise ValueError("Context key mismatch")
                p=lookup[k]
                if (c["player"]!=p.player or c["team"]!=p.team or number(c["minutes"])!=p.minutes
                        or int(c["matches_with_role"])!=p.matches_with_role):
                    raise ValueError("Context metadata mismatch")
                parsed={name:(None if c[name]=="" else number(c[name])) for name in PERFORMANCE}
                if any(v is not None and (v<0 or (name.endswith("_pct") and v>100)) for name,v in parsed.items()):
                    raise ValueError("Invalid context value")
                parsed.update({name:int(c[name]) for name in ("passes","open_passes","dribbles","nonpenalty_shots")})
                if any(parsed[name]<0 for name in ("passes","open_passes","dribbles","nonpenalty_shots")):
                    raise ValueError("Invalid context denominator")
                context[k]=parsed
        if set(context)!=set(lookup):
            raise ValueError("Context population mismatch")
        if any(sum(c[name] is None for c in context.values())!=r["performance_missing"][name] for name in PERFORMANCE):
            raise ValueError("Context null count mismatch")
        return cls(specs,rows,context,hashes)

    def find(self,name="",role=None,tournament=None,player_id=None,team_id=None):
        needle=folded(name.strip())
        if role is not None and role not in self.specs:
            raise ValueError("Unsupported role")
        if tournament is not None and tournament not in PARTITIONS:
            raise ValueError("Unknown tournament")
        return [p for p in self.profiles
                if (not needle or needle in folded(p.player)) and (role is None or p.key.role==role)
                and (tournament is None or p.key.tournament==tournament)
                and (player_id is None or p.key.player_id==player_id)
                and (team_id is None or p.key.team_id==team_id)]

    def resolve(self,player_id,role=None,tournament=None,team_id=None):
        matches=self.find(role=role,tournament=tournament,player_id=player_id,team_id=team_id)
        if not matches:
            raise ValueError("No eligible matching query profile")
        if len(matches)!=1:
            raise ValueError("Ambiguous query; specify role, tournament and/or team ID: "
                             +json.dumps([p.metadata() for p in matches],ensure_ascii=False))
        return matches[0].key

    def neighbors(self,query_key,k=10,filters=None):
        if isinstance(k,bool) or not isinstance(k,int) or k<=0:
            raise ValueError("k must be a positive integer")
        if query_key not in self.by_key:
            raise ValueError("Unknown query profile")
        filters=filters or CandidateFilters()
        q=self.by_key[query_key]
        spec=self.specs[q.key.role]
        ranked=[]
        for c in self.by_role[q.key.role]:
            # Exclude every profile of the same provider ID, not merely this row.
            if c.key.player_id==q.key.player_id or not filters.accepts(c):
                continue
            d2=squared_distance(q,c,spec)
            ranked.append((d2,c.key,c))
        ranked.sort(key=lambda t:(t[0],t[1]))
        available_profiles=len(ranked)
        available_players=len({c.key.player_id for _,_,c in ranked})
        if filters.distinct_players:
            seen=set()
            unique=[]
            for item in ranked:
                pid=item[2].key.player_id
                if pid not in seen:
                    unique.append(item)
                    seen.add(pid)
            ranked=unique
        output=[]
        for rank,(d2,_,c) in enumerate(ranked[:k],1):
            distance=math.sqrt(d2)
            output.append({"rank":rank,"profile":c.metadata(),"distance":distance,"squared_distance":d2,
                           "closeness_percentile":closeness_percentile(distance,self.references[q.key.role]),
                           "explanation":explain(q,c,spec,d2),"performance_context":dict(self.context.get(c.key,{}))})
        return {"version":VERSION,"query":q.metadata(),"query_performance_context":dict(self.context.get(q.key,{})),
                "role":q.key.role,"distance":"weighted Euclidean on frozen role-specific normalized style",
                "score":"empirical midrank of closeness against distinct-player profile pairs in the full role reference, not a probability or a talent score",
                "reference_profiles":len(self.by_role[q.key.role]),"reference_pairs":len(self.references[q.key.role]),
                "filters":{"tournaments":list(filters.tournaments),"team_ids":list(filters.team_ids),
                           "min_minutes":filters.min_minutes,"distinct_players":filters.distinct_players},
                "available_profiles":available_profiles,"available_distinct_players":available_players,
                "requested_k":k,"returned":len(output),"neighbors":output}


def export_csv(result,path):
    """Flat result for analyst review; JSON retains full feature contributions."""
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fields=["rank",*PROFILE_KEY,"player","team","minutes","matches_with_role",
            "distance","closeness_percentile","closest_features","largest_gap_features"]
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        for x in result["neighbors"]:
            writer.writerow({"rank":x["rank"],**x["profile"],"distance":x["distance"],
                             "closeness_percentile":x["closeness_percentile"],
                             "closest_features":";".join(x["explanation"]["closest_features"]),
                             "largest_gap_features":";".join(x["explanation"]["largest_gap_features"])})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase2",type=Path,default=Path("output/phase2"))
    sub=parser.add_subparsers(dest="command",required=True)
    find=sub.add_parser("find",help="Search eligible historical profiles")
    find.add_argument("--name",default="")
    find.add_argument("--role",choices=sorted(ROLE_GROUPS))
    find.add_argument("--tournament",choices=sorted(PARTITIONS))
    find.add_argument("--player-id",type=int)
    near=sub.add_parser("neighbors",help="Query exact same-role KNN")
    near.add_argument("--player-id",type=int,required=True)
    near.add_argument("--role",choices=sorted(ROLE_GROUPS))
    near.add_argument("--tournament",choices=sorted(PARTITIONS),help="Query profile's tournament")
    near.add_argument("--team-id",type=int,help="Query profile's selection")
    near.add_argument("--candidate-tournament",choices=sorted(PARTITIONS),action="append",default=[])
    near.add_argument("--candidate-team-id",type=int,action="append",default=[])
    near.add_argument("--min-minutes",type=float,default=270.)
    near.add_argument("--k",type=int,default=10)
    near.add_argument("--all-profiles",action="store_true",help="Allow multiple profiles of candidate identities")
    near.add_argument("--json",type=Path,help="Private JSON output with explanations")
    near.add_argument("--csv",type=Path,help="Private analyst ranking export")
    args=parser.parse_args()
    try:
        engine=SimilarityEngine.load(args.phase2)
        if args.command=="find":
            result=[p.metadata() for p in engine.find(args.name,args.role,args.tournament,args.player_id)]
        else:
            q=engine.resolve(args.player_id,args.role,args.tournament,args.team_id)
            filters=CandidateFilters(tuple(args.candidate_tournament),tuple(args.candidate_team_id),args.min_minutes,not args.all_profiles)
            result=engine.neighbors(q,args.k,filters)
            if args.json:
                args.json.parent.mkdir(parents=True,exist_ok=True)
                args.json.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
            if args.csv:
                export_csv(result,args.csv)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError,OSError,KeyError,TypeError) as e:
        parser.exit(2,f"Error: {e}\n")


if __name__=="__main__":
    main()
