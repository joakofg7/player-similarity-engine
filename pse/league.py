"""CC BY 4.0 Wyscout/Pappalardo league-season analysis; independent of StatsBomb."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import random
import re
from statistics import median
import urllib.request
import zipfile

try:
    import numpy as np
except ImportError:
    np=None # source/exposure rules and static tests remain standard-library only

from .style import fit_feature, apply_scaler, spearman, CORRELATION_LIMIT

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.7.0"
DOI = "10.6084/m9.figshare.c.4415000.v5"
PAPER = "10.1038/s41597-019-0247-7"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
# Published article metadata, verified against the Figshare downloads.
FILES = {
    "players.json": (15073721, 1737347, "f28ddf6326281efeda6488b2169f5609"),
    "teams.json": (15073697, 27404, "1381ff9449f21105090729cf0e086b5b"),
    "competitions.json": (15073685, 1209, "3dc210a4805dda5337b0ff9f7eaa407a"),
    "matches.zip": (14464622, 645097, "51d80beb17480919f69a53a0152c2d71"),
    "events.zip": (14464685, 77323413, "7c20e8647e7eda58d7838a0c7b1ec6ab"),
    "eventid2name.csv": (21385245,1001,"46daf16100ece0c743eedc9adcfea162"),
    "tags2name.csv": (21385239,1754,"e7acb14918d00e40c80a898b1da8fc39"),
}
# Country, competition id, season id, match inventory, event inventory, clubs.
LEAGUES = {
    "england": ("England",364,181150,380,643150,20),
    "france": ("France",412,181189,380,632807,20),
    "germany": ("Germany",426,181137,306,519407,18),
    "italy": ("Italy",524,181248,380,647372,20),
    "spain": ("Spain",795,181144,380,628659,20),
}
ROLES = {"Defender":"DEF","Midfielder":"MID","Forward":"FWD"}
MIN_MINUTES, MIN_MATCHES = 900, 10
SEED = 7026
JOINT_TRIALS = 12

# Each feature measures recorded event behaviour, not quality or unobserved tracking.
GROUPS = {
    "DEF": {
        "distribution": ("open_passes_per90","long_pass_share"),
        "defending": ("ground_def_duels_per90","interceptions_per90","clearances_per90","aerial_duels_per90"),
        "progression": ("progressive_passes_per90","final_third_passes_per90"),
        "location": ("mean_event_x_share","wide_event_share"),
    },
    "MID": {
        "distribution": ("open_passes_per90","long_pass_share"),
        "progression": ("progressive_passes_per90","final_third_passes_per90"),
        "creation": ("key_passes_per90","box_entry_passes_per90","crosses_per90"),
        "duels": ("ground_def_duels_per90","take_ons_per90","interceptions_per90"),
        "location": ("mean_event_x_share","wide_event_share"),
    },
    "FWD": {
        "shooting": ("nonpenalty_shots_per90",),
        "link_play": ("open_passes_per90","progressive_passes_per90"),
        "creation": ("key_passes_per90","crosses_per90","box_entry_passes_per90"),
        "duels": ("take_ons_per90","aerial_duels_per90"),
        "location": ("mean_event_x_share","wide_event_share"),
    },
}
COUNTS = (
    "open_passes","long_passes","pass_geometry","progressive_passes","final_third_passes","box_entry_passes",
    "crosses","key_passes","ground_def_duels","aerial_duels","interceptions","clearances","take_ons",
    "nonpenalty_shots","location_events","wide_events","x_sum","pass_accurate","pass_tagged","shot_goals",
)

def sha(path, kind="sha256"):
    with Path(path).open("rb") as f: return hashlib.file_digest(f,kind).hexdigest()

def acquire(raw, download=False):
    raw=Path(raw); raw.mkdir(parents=True,exist_ok=True)
    records=[]
    for name,(file_id,size,md5) in FILES.items():
        path=raw/name
        url=f"https://ndownloader.figshare.com/files/{file_id}"
        if not path.exists() and download:
            temp=path.with_suffix(path.suffix+".part")
            with urllib.request.urlopen(url,timeout=180) as r,temp.open("wb") as w:
                while chunk:=r.read(1024*1024): w.write(chunk)
            if temp.stat().st_size!=size or sha(temp,"md5")!=md5:
                raise ValueError(f"{name}: downloaded file checksum mismatch")
            temp.replace(path)
        if not path.exists() or path.stat().st_size!=size or sha(path,"md5")!=md5:
            raise ValueError(f"{name}: missing or failed Figshare size/MD5 verification")
        records.append({"file":name,"id":file_id,"bytes":size,"md5":md5,"sha256":sha(path),"url":url})
    return records

def keyed(items, key):
    d={int(x[key]):x for x in items}
    if len(d)!=len(items): raise ValueError(f"duplicate {key}")
    return d

def minute(x):
    # Source substitution/dismissal minute; extra time/stoppage excluded.
    if isinstance(x,bool) or not str(x).isdigit(): raise ValueError("invalid nominal minute")
    v=int(x)
    if v>130: raise ValueError("invalid nominal minute")
    return min(v,90)

def exposure(formation):
    """Use only the reported line-up, substitution chain and roster red-card minutes."""
    starters=keyed(formation["lineup"],"playerId")
    bench=keyed(formation["bench"],"playerId")
    if len(starters)!=11 or set(starters)&set(bench):
        raise ValueError("invalid line-up")
    subs=formation["substitutions"]
    if not isinstance(subs,list): raise ValueError("missing substitution list")
    active={p:0 for p in starters}; intervals={}; red={}
    for p,item in {**starters,**bench}.items():
        value=item.get("redCards")
        if value not in (0,"0",None,"null",""):
            red[p]=minute(value)
    # Combine source recorded minute; when a dismissal and substitution coincide,
    # process dismissal first and refuse contradictory source membership.
    changes=[(minute(s["minute"]),1,int(s["playerOut"]),int(s["playerIn"])) for s in subs]
    changes.extend((m,0,p,0) for p,m in red.items())
    # Preserve same-minute order as recorded in substitution list.
    for m,kind,p,new in sorted(changes,key=lambda c:(c[0],c[1])):
        if kind==0:
            # Dismissals of bench/already-substituted players do not alter exposure.
            if p not in active: continue
            start=active.pop(p)
            if m<start: raise ValueError("dismissal before entry")
            intervals[p]=(start,m)
        else:
            if p not in active or new not in bench or new in active or new in intervals or red.get(new,91)<=m:
                raise ValueError("invalid substitution chain")
            start=active.pop(p)
            if m<start: raise ValueError("substitution before entry")
            intervals[p]=(start,m); active[new]=m
    intervals.update({p:(s,90) for p,s in active.items()})
    if any(not 0<=s<=e<=90 for s,e in intervals.values()): raise ValueError("invalid exposure")
    # Conservation; no duplicate or overlapping individual spells.
    if sum(e-s for s,e in intervals.values())>990: raise ValueError("team exposure exceeds 11 x 90")
    return intervals

def location(pos):
    return isinstance(pos,dict) and all(isinstance(pos.get(k),(float,int)) and not isinstance(pos.get(k),bool) and 0<=pos[k]<=100 for k in ("x","y"))

def event_counts(e, counts, audit):
    typ=int(e["eventId"]); raw_sub=e["subEventId"]
    sub=int(raw_sub) if str(raw_sub).isdigit() else -1
    if sub==-1: audit["missing_subevent_id"]+=1
    tags={int(t["id"]) for t in e["tags"]}; positions=e["positions"]
    if typ==8:
        counts["open_passes"]+=1
        counts["crosses"]+=sub==80
        counts["key_passes"]+=bool(tags&{301,302})
        counts["pass_tagged"]+=bool(tags&{1801,1802})
        counts["pass_accurate"]+=1801 in tags and 1802 not in tags
        if {1801,1802}<=tags: audit["ambiguous_pass_accuracy"]+=1
        if len(positions)>=2 and location(positions[0]) and location(positions[1]):
            a,b=positions[:2]; dx,dy=b["x"]-a["x"],b["y"]-a["y"]
            counts["pass_geometry"]+=1
            counts["long_passes"]+=math.hypot(dx*1.05,dy*.68)>=30
            counts["progressive_passes"]+=dx>=10
            counts["final_third_passes"]+=a["x"]<100/3*2<=b["x"]
            box=lambda p:p["x"]>=84 and 20<=p["y"]<=80
            counts["box_entry_passes"]+=not box(a) and box(b)
        else: audit["pass_geometry_missing"]+=1
    counts["ground_def_duels"]+=typ==1 and sub==12
    counts["aerial_duels"]+=typ==1 and sub==10
    counts["interceptions"]+=1401 in tags
    counts["clearances"]+=sub==71 or 1501 in tags
    counts["take_ons"]+=typ==1 and sub==11 and bool(tags&{503,504})
    if typ==10:
        counts["nonpenalty_shots"]+=1
        counts["shot_goals"]+=101 in tags
    # Involvement positions, not tracking: only open-play ball actions and duels.
    if typ in (1,7,8,10):
        if positions and location(positions[0]):
            p=positions[0];counts["location_events"]+=1;counts["x_sum"]+=p["x"]
            counts["wide_events"]+=p["y"]<=20 or p["y"]>=80
        else:audit["involvement_geometry_missing"]+=1

def decode_archive(z, prefix, country):
    return json.loads(z.read(f"{prefix}_{country}.json"))

def extract(raw):
    raw=Path(raw)
    players=keyed(json.loads((raw/"players.json").read_text()),"wyId")
    teams=keyed(json.loads((raw/"teams.json").read_text()),"wyId")
    all_profiles=defaultdict(list); audits={}; all_ids=set(); all_event_ids=set()
    with zipfile.ZipFile(raw/"matches.zip") as mz,zipfile.ZipFile(raw/"events.zip") as ez:
        for league,(country,comp,season,nmatches,nevents,nteam) in LEAGUES.items():
            ms=keyed(decode_archive(mz,"matches",country),"wyId")
            club_ids=set();opponents=Counter(); ledger={}; all_exposure={}; ad=Counter()
            if len(ms)!=nmatches or set(ms)&all_ids: raise ValueError("fixture coverage/identity mismatch")
            all_ids.update(ms)
            for match,m in ms.items():
                if m["competitionId"]!=comp or m["seasonId"]!=season or m["status"]!="Played" or m["duration"]!="Regular" or len(m["teamsData"])!=2:
                    raise ValueError(f"wrong match inventory: {match}")
                sides={int(k):v for k,v in m["teamsData"].items()}
                if set(x["side"] for x in sides.values())!={"home","away"}: raise ValueError("invalid home/away")
                home=next(t for t,x in sides.items() if x["side"]=="home");away=next(t for t,x in sides.items() if x["side"]=="away")
                opponents[home,away]+=1
                club_ids.update(sides)
                for team,td in sides.items():
                    if team!=td["teamId"] or team not in teams: raise ValueError("unknown fixture team")
                    ad["team_matches"]+=1
                    try: ex=exposure(td["formation"])
                    except (KeyError,ValueError,TypeError) as err:
                        ad["excluded_team_matches"]+=1;ad["exclusion_"+str(err)]+=1;continue
                    all_exposure[match,team]=ex
                    for p,(start,end) in ex.items():
                        if p not in players:
                            ad["unknown_player_appearances"]+=1;ad["unknown_player_minutes"]+=end-start;continue
                        role=ROLES.get(players[p]["role"]["name"])
                        if role is None: ad["goalkeeper_appearances"]+=1;continue
                        if end<=start:ad["zero_nominal_minute_appearances"]+=1;continue
                        ledger[match,team,p]=[start,end,Counter({k:0 for k in COUNTS})]
            if len(club_ids)!=nteam or len(opponents)!=nteam*(nteam-1) or set(opponents.values())!={1}:
                raise ValueError("season schedule incomplete")
            es=decode_archive(ez,"events",country)
            ad["matches"]=len(ms);ad["clubs"]=len(club_ids);ad["source_events"]=len(es)
            if len(es)!=nevents: raise ValueError(f"{league}: expected {nevents} events, got {len(es)}")
            for e in es:
                mid,tid,pid,eid=map(int,(e["matchId"],e["teamId"],e["playerId"],e["id"]))
                if eid in all_event_ids:raise ValueError("event ID duplicated")
                all_event_ids.add(eid)
                if mid not in ms or str(tid) not in ms[mid]["teamsData"]: raise ValueError("event fixture/team mismatch")
                tm=e["eventSec"]; period=e["matchPeriod"]
                if period not in ("1H","2H") or not isinstance(tm,(float,int)) or not math.isfinite(tm) or tm<0:
                    raise ValueError("invalid regulation event clock")
                if tm>2700:ad["excluded_stoppage_events"]+=1;continue
                key=(mid,tid,pid)
                if (mid,tid) not in all_exposure:ad["excluded_team_match_events"]+=1;continue
                if pid==0:ad["unassigned_events"]+=1;continue
                if key not in ledger:ad["outside_outfield_positive_exposure_events"]+=1;continue
                start,end,counts=ledger[key]; t=(45 if period=="2H" else 0)+tm/60
                if t<start-1 or t>end+1:
                    ad["outside_nominal_interval_events"]+=1;continue
                ad["included_outfield_events"]+=1
                event_counts(e,counts,ad)
            del es
            source_categories=("excluded_stoppage_events","excluded_team_match_events","unassigned_events","outside_outfield_positive_exposure_events","outside_nominal_interval_events","included_outfield_events")
            if sum(ad[k] for k in source_categories)!=nevents:raise ValueError("event accounting mismatch")
            for (mid,tid,pid),(s,e,c) in ledger.items():
                role=ROLES[players[pid]["role"]["name"]]
                if not (c["long_passes"]<=c["pass_geometry"]<=c["open_passes"] and c["crosses"]<=c["open_passes"] and c["wide_events"]<=c["location_events"] and c["shot_goals"]<=c["nonpenalty_shots"]):
                    raise ValueError("metric denominator invariant")
                all_profiles[league,tid,pid,role].append((mid,e-s,dict(c)))
            ad["outfield_appearances"]=len(ledger)
            ad["profile_season_keys"]=len({(t,p) for _,t,p in ledger})
            ad["eligible_team_match_share"]=(ad["team_matches"]-ad["excluded_team_matches"])/ad["team_matches"]
            audits[league]=dict(sorted(ad.items()))
            print(f"{league}: {nmatches} matches, {nevents:,} events, {ad['outfield_appearances']:,} appearances, {ad['excluded_team_matches']} excluded team-matches",flush=True)
    return all_profiles,players,teams,audits

def combine(parts):
    minutes=sum(p[1] for p in parts)
    c=Counter()
    for _,_,counts in parts:c.update(counts)
    if minutes<=0:raise ValueError("no exposure")
    return minutes,c

def values(minutes,c):
    out={k+"_per90":c[k]*90/minutes for k in COUNTS if k not in ("x_sum","location_events","wide_events","pass_geometry","pass_tagged","pass_accurate","shot_goals")}
    out["long_pass_share"]=c["long_passes"]/c["pass_geometry"] if c["pass_geometry"]>=20 else None
    out["mean_event_x_share"]=c["x_sum"]/(100*c["location_events"]) if c["location_events"]>=20 else None
    out["wide_event_share"]=c["wide_events"]/c["location_events"] if c["location_events"]>=20 else None
    return out

def fit_role(role, records):
    groups=GROUPS[role];features={}
    for f in [f for fs in groups.values() for f in fs]:
        vs=[r["values"][f] for r in records]
        # All shares are bounded [0,1] and use the same robust share transform.
        scaler,diag=fit_feature("long_pass_share" if f.endswith("_share") else f,vs)
        if scaler:features[f]=(vs,scaler)
    chosen=[];counts=Counter()
    for _ in range(2):
        for group,fs in groups.items():
            if len(chosen)>=8:break
            for f in fs:
                if f not in features or any(f==x[0] for x in chosen):continue
                if any(abs(spearman(features[f][0],features[g][0]))>=CORRELATION_LIMIT for g,_ in chosen):continue
                chosen.append((f,group));counts[group]+=1;break
    if len(counts)<3:raise ValueError(f"{role}: fewer than three independent feature groups")
    specs=[{"name":f,"group":g,"weight":1/(len(counts)*counts[g]),**features[f][1]} for f,g in chosen]
    return specs

def vector(v,spec):return np.array([apply_scaler(v[f["name"]],f) for f in spec],dtype=float)

def ranking(q, matrix, ids, query_id, weights, k=5):
    d2=np.sum((matrix-q)**2*weights,axis=1)
    order=np.argsort(d2,kind="stable")
    seen={query_id};result=[]
    for ix in order:
        id_=int(ids[ix])
        if id_ in seen:continue
        seen.add(id_);result.append(int(ix))
        if len(result)==k:break
    return result

def pca_projection(matrix,weights,ids):
    x=matrix*np.sqrt(weights);x-=x.mean(axis=0)
    _,s,vt=np.linalg.svd(x,full_matrices=False)
    coords=x@vt[:2].T
    # Make component signs deterministic.
    for j in range(2):
        if vt[j,np.argmax(np.abs(vt[j]))]<0:coords[:,j]*=-1
    axes=(s*s/np.sum(s*s))[:2]
    # Distinct-player recall relative to the exact full-dimensional neighbours.
    recall=[]
    for i in range(len(x)):
        top=ranking(matrix[i],matrix,ids,int(ids[i]),weights)
        projected=ranking(coords[i],coords,ids,int(ids[i]),np.ones(2))
        recall.append(len(set(ids[top])&set(ids[projected]))/5)
    return coords,axes,float(np.mean(recall))

def identity_overlap(a,b,ids):
    return len(set(ids[a])&set(ids[b]))/5

def decode_catalog_name(value):
    """Decode literal Unicode escapes in the source catalogue, preserving existing accents."""
    return re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1),16)), value)

def profile_records(raw):
    ledger,players,teams,coverage=extract(raw)
    eligible=[];counts=Counter()
    for key,parts in sorted(ledger.items()):
        league,team,pid,role=key;minutes,c=combine(parts)
        if minutes<MIN_MINUTES or len(parts)<MIN_MATCHES:
            counts["below_exposure_gate"]+=1;continue
        v=values(minutes,c)
        # Input metadata is historical club identity, not currentTeamId or age.
        p=players[pid]
        name=" ".join(x for x in (p.get("firstName"),p.get("middleName"),p.get("lastName")) if x).strip() or p["shortName"]
        # Some source names are literal escaped Unicode sequences; decode only valid escapes.
        name=decode_catalog_name(name)
        short=decode_catalog_name(p.get("shortName") or name)
        rec={"t":league,"teamId":team,"id":pid,"role":role,"name":short,"fullName":name,"team":decode_catalog_name(teams[team]["name"]),"minutes":minutes,"matches":len(parts),"values":v,"counts":c,"parts":parts}
        eligible.append(rec)
        counts["eligible"]+=1
    return eligible,coverage,dict(counts)

def fit_payload(records):
    if np is None: raise RuntimeError('Install requirements-phase4.txt to fit the league model')
    roles={};output=[];diagnostics={};rng=random.Random(SEED)
    for role in sorted({p["role"] for p in records}):
        rows=[p for p in records if p["role"]==role]
        spec=fit_role(role,rows);weights=np.array([f["weight"] for f in spec])
        ids=np.array([p["id"] for p in rows]);matrix=np.vstack([vector(p["values"],spec) for p in rows])
        if not np.all(np.isfinite(matrix)) or not math.isclose(sum(weights),1):raise ValueError("invalid vector/weights")
        base=[ranking(x,matrix,ids,int(pid),weights) for x,pid in zip(matrix,ids)]
        coords,axes,recall=pca_projection(matrix,weights,ids)
        variants=[];supports=[];lomo=[];weight_stability=[]
        for i,p in enumerate(rows):
            alternatives=[];counts=Counter();overlap=[]
            for _,minutes,events in p["parts"]:
                remaining=p["counts"].copy();remaining.subtract(events)
                rv=values(p["minutes"]-minutes,remaining)
                if any(rv[f["name"]] is None for f in spec):continue
                alt=vector(rv,spec);alternatives.append(alt)
                rank=ranking(alt,matrix,ids,p["id"],weights)
                counts.update(str(int(ids[j])) for j in rank)
                overlap.append(identity_overlap(base[i],rank,ids))
            if not alternatives:raise ValueError("no valid match omission alternatives")
            variants.append(alternatives);supports.append(dict(counts));lomo.append(float(np.mean(overlap)))
            wstats=[]
            for group in sorted({f["group"] for f in spec}):
                for multiplier in (.5,1.5):
                    w=weights*np.array([multiplier if f["group"]==group else 1 for f in spec]);w/=w.sum()
                    wstats.append(identity_overlap(base[i],ranking(matrix[i],matrix,ids,p["id"],w),ids))
            weight_stability.append(float(np.mean(wstats)))
        joint=np.zeros(len(rows))
        for _ in range(JOINT_TRIALS):
            perturbed=np.vstack([rng.choice(v) for v in variants])
            for i,p in enumerate(rows):
                joint[i]+=identity_overlap(base[i],ranking(perturbed[i],perturbed,ids,p["id"],weights),ids)
        joint/=JOINT_TRIALS
        roles[role]={"features":[{k:f[k] for k in ("name","group","weight")} for f in spec],"variance":float(sum(axes)),"axes":axes.tolist(),"recall":recall,"clusterStatus":"not_evaluated_league"}
        for i,p in enumerate(rows):
            output.append({**{k:p[k] for k in ("t","teamId","id","role","name","fullName","team","minutes","matches")},
                           "raw":[p["values"][f["name"]] for f in spec],"z":matrix[i].tolist(),"pca":coords[i].tolist(),
                           "valid":len(variants[i]),"attempts":p["matches"],"overlap":lomo[i],"joint":float(joint[i]),"weight":weight_stability[i],"support":supports[i]})
        diagnostics[role]={"profiles":len(rows),"unique_players":len(set(ids.tolist())),"selected_features":spec,"candidate_features":GROUPS[role],"pca_variance":float(sum(axes)),"pca_top5_identity_recall":recall,"valid_omissions":sum(map(len,variants)),"attempted_omissions":sum(p["matches"] for p in rows),"lomo_top5_mean":float(np.mean(lomo)),"bilateral_trials":JOINT_TRIALS,"bilateral_top5_mean":float(np.mean(joint)),"block_weight_top5_mean":float(np.mean(weight_stability))}
        print(role,diagnostics[role]["profiles"],"profiles; selected",[f["name"] for f in spec],flush=True)
    return {"version":VERSION,"mode":"league","source":"Wyscout / Pappalardo & Massucco (2019), adapted under CC BY 4.0","revision":DOI,"season":"2017/18","roles":roles,"profiles":sorted(output,key=lambda p:(p["t"],p["teamId"],p["id"],p["role"]))},diagnostics

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",type=Path,default=Path("data/wyscout/raw"))
    parser.add_argument("--download",action="store_true")
    parser.add_argument("--out",type=Path,default=Path("output/phase7"))
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    manifest=acquire(args.raw,args.download)
    records,coverage,gate=profile_records(args.raw)
    payload,diags=fit_payload(records)
    report={"status":"PASS","version":VERSION,"season":"2017/18","source_doi":DOI,"paper_doi":PAPER,"licence":LICENSE,"source_manifest":manifest,"coverage":coverage,"gate":gate,"roles":diags,"profiles":len(payload["profiles"]),"unique_players":len({p["id"] for p in payload["profiles"]}),"matches":sum(x["matches"] for x in coverage.values()),"events":sum(x["source_events"] for x in coverage.values()),"leagues":len(coverage),"limitations":["One historical season; not current recruitment data","Source catalogue role, not match-specific position","Nominal regulation minutes; source minute rounding; one-minute attribution tolerance","No tracking, xG, pressure, or league-strength adjustment","No sporting/video validation; clustering not evaluated for this edition"]}
    (args.out/"league_audit.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    (args.out/"league_payload.json").write_text(json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False))
    print({k:report[k] for k in ("status","matches","events","profiles","unique_players")},flush=True)

if __name__=="__main__":main()
