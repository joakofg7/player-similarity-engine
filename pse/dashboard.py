"""Generate one self-contained dashboard: public synthetic demo or verified private history."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import random

from .archetypes import fit_pca, pca_diagnostics, identity_samples
from .features import METRICS
from .similarity import Feature, Profile, ProfileKey, RoleSpec
from .source import REVISION, digest
from .style import ROLE_GROUPS, role_fit, transform_row
from .validation import (Vector, aggregate, compare, load_inputs, mean_metrics,
                         omission_variants, ranking, profile_key, reweight, JOINT_TRIALS, SEED)

ROOT=Path(__file__).resolve().parents[1]
DEMO_SEED=62026
VERSION="0.6.0"


def check_artifact(path,report,field,name):
    if digest(path/name)!=report[field][name]:
        raise ValueError(f"Artifact hash mismatch: {name}")


def build_payload(profiles,specs,matches,pca,diagnostics,mode,stability=None,expected_support=None):
    weights={r:[f.weight for f in s.features] for r,s in specs.items()}
    vectors={p.key:Vector(p.key,p.normalized) for p in profiles}
    cohorts=defaultdict(list)
    for k in sorted(vectors):cohorts[k.role].append(vectors[k])
    output=[]
    variant_map={p.key:omission_variants(p,matches[p.key],specs[p.key.role]) for p in profiles}
    demo_joint=defaultdict(list)
    if mode=="demo":
        rng=random.Random(SEED)
        for _ in range(JOINT_TRIALS):
            perturbed={key:option["vector"] for key in sorted(vectors)
                       if (option:=rng.choice(variant_map[key]))["vector"] is not None}
            for key,query in sorted(perturbed.items()):
                eligible=[c for c in cohorts[key.role] if c.key in perturbed]
                original=ranking(vectors[key],eligible,weights[key.role])
                if len(original)>=5:
                    demo_joint[key].append(compare(original,ranking(query,[perturbed[c.key] for c in eligible],weights[key.role])))
    for p in sorted(profiles,key=lambda p:p.key):
        q=p.key; w=weights[q.role]; cs=cohorts[q.role]
        base=ranking(vectors[q],cs,w)
        variants=variant_map[q]
        support=Counter(); scores=[]
        for variant in variants:
            if variant["vector"] is None:continue
            rank=ranking(variant["vector"],cs,w)
            scores.append(compare(base,rank))
            support.update(k.player_id for k,d in rank[:5])
        metrics=mean_metrics(scores)
        omits=len(scores)
        if expected_support is not None:
            for k,d in base[:5]:
                expected=expected_support[q,k.player_id]
                actual=support[k.player_id]/omits if omits else None
                if (actual is None)!=(expected is None) or (actual is not None and not math.isclose(actual,expected,abs_tol=1e-10)):
                    raise ValueError("Phase 5 neighbour support mismatch")
        if stability is not None:
            row=stability[q]
            if int(row["valid_omissions"])!=omits or int(row["omission_attempts"])!=len(variants):
                raise ValueError("Phase 5 omission coverage mismatch")
            if omits and not math.isclose(float(row["lomo_top5_overlap"]),metrics["top5_overlap"],abs_tol=1e-10):
                raise ValueError("Phase 5 stability metric mismatch")
        else:
            joint=mean_metrics(demo_joint[q])
            weight_trials=[compare(base,ranking(vectors[q],cs,reweight(specs[q.role],group,m)))
                           for group in sorted({f.group for f in specs[q.role].features}) for m in (.5,1.5)]
            weighted=mean_metrics(weight_trials)
            row={"joint_top5_overlap":joint["top5_overlap"] if joint else None,
                 "weight_top5_overlap":weighted["top5_overlap"] if weighted else None}
        output.append({"t":q.tournament,"teamId":q.team_id,"id":q.player_id,"role":q.role,
                       "name":p.player,"team":p.team,"minutes":p.minutes,"matches":p.matches_with_role,
                       "raw":list(p.raw),"z":list(p.normalized),"pca":pca[q],
                       "valid":omits,"attempts":len(variants),
                       "overlap":metrics["top5_overlap"] if metrics else None,
                       "joint":float(row["joint_top5_overlap"]) if row.get("joint_top5_overlap") not in (None,"") else None,
                       "weight":float(row["weight_top5_overlap"]) if row.get("weight_top5_overlap") not in (None,"") else None,
                       "support":dict(support)})
    roles={r:{"features":[{"name":f.name,"group":f.group,"weight":f.weight} for f in s.features],
              **diagnostics[r]} for r,s in sorted(specs.items())}
    return {"version":VERSION,"mode":mode,"roles":roles,"profiles":output,
            "source":"Synthetic simulation (not StatsBomb data)" if mode=="demo" else "StatsBomb Open Data",
            "revision":None if mode=="demo" else REVISION}


def private_payload(phase1,phase2,phase4,phase5):
    phase4,phase5=Path(phase4),Path(phase5)
    engine,rows,matches,_=load_inputs(phase1,phase2)
    a4=json.loads((phase4/"archetype_audit.json").read_text())
    a5=json.loads((phase5/"validation_audit.json").read_text())
    for a in (a4,a5):
        if a["status"]!="PASS" or a["source_revision"]!=REVISION or a["phase2_artifact_hashes"]!=dict(engine.source_hashes):
            raise ValueError("Phase 4/5 gate or lineage mismatch")
    for name in ("role_models.json","profile_projection.csv"):
        check_artifact(phase4,a4,"private_artifact_hashes",name)
    for name in ("profile_stability.csv","neighbor_omission_support.csv"):
        check_artifact(phase5,a5,"private_artifact_hashes",name)
    with (phase4/"profile_projection.csv").open(newline="",encoding="utf-8") as f:
        pca={profile_key(r):[float(r["pc1"]),float(r["pc2"])] for r in csv.DictReader(f)}
    with (phase5/"profile_stability.csv").open(newline="",encoding="utf-8") as f:
        stability={profile_key(r):r for r in csv.DictReader(f)}
    with (phase5/"neighbor_omission_support.csv").open(newline="",encoding="utf-8") as f:
        support={(profile_key(r),int(r["candidate_player_id"])):float(r["top5_omission_support"]) if r["top5_omission_support"] else None for r in csv.DictReader(f)}
    if set(pca)!=set(engine.by_key) or set(stability)!=set(engine.by_key):
        raise ValueError("Phase 4/5 profile population mismatch")
    diagnostics={r:{"variance":a["pca"]["variance_2d"],"recall":a["pca"]["distinct_top5_recall_mean"],
                    "axes":a["pca"]["variance_ratio"][:2],"clusterStatus":a["cluster_status"]}
                 for r,a in a4["roles"].items()}
    return build_payload(engine.profiles,engine.specs,matches,pca,diagnostics,"private",stability,support)


def demo_payload():
    """Entirely simulated event counts, original role metric definitions; no input cache."""
    rng=random.Random(DEMO_SEED)
    import numpy as np
    # Invented teams and editions deliberately do not correspond to historical teams.
    teams=("Atlas XI","Boreal XI","Cobalto XI","Delta XI","Épsilon XI","Fénix XI")
    # Independent simulation means, not estimated from historical exports.
    rates={"passes":38,"open_passes":34,"progressive_passes":5,"final_third_passes":6,
           "box_entry_passes":2,"long_passes":6,"crosses":3,"shot_assists":2,
           "carries":28,"progressive_carries":5,"final_third_carries":4,"box_entry_carries":2,
           "dribbles":3,"nonpenalty_shots":2,"pressures":15,"tackles":2,"interceptions":2,
           "blocks":1.5,"clearances":3,"recoveries":6,"dispossessed":2,"miscontrols":2}
    profiles=[];specs={};matches={};pca={};diagnostics={}
    for ri,role in enumerate(sorted(ROLE_GROUPS)):
        items=[]; metas={}
        for i in range(18):
            # Two identities repeat in the second edition to exercise de-duplication.
            id_=1000+ri*100+(i if i<16 else i-16)
            tournament="demo-a" if i<9 else "demo-b"
            team_id=1+(i%6);team=teams[team_id-1]
            k=ProfileKey(tournament,team_id,id_,role)
            # Independent per-profile style multipliers and per-match perturbations.
            lat={f:rng.uniform(.5,1.8) for f in rates}
            parts=[]
            for j in range(5+i%2):
                minutes=66+rng.randrange(27);exposure=minutes*60
                d={**k.as_dict(),"exposure_seconds":exposure,"match_id":10000+ri*1000+i*10+j}
                d.update({f:0 for f in METRICS})
                for f,rate in rates.items():
                    d[f]=max(0,round(rate*lat[f]*(minutes/90)*rng.uniform(.65,1.35)))
                d["open_passes"]=max(12,d["open_passes"])
                d["passes"]=max(d["open_passes"]+3,d["passes"])
                for f in ("progressive_passes","final_third_passes","box_entry_passes","long_passes","crosses","shot_assists"):
                    d[f]=min(d[f],d["open_passes"])
                d["carries"]=max(8,d["carries"])
                for f in ("progressive_carries","final_third_carries","box_entry_carries"):d[f]=min(d[f],d["carries"])
                d["completed_passes"]=round(.8*d["passes"])
                d["open_completed_passes"]=min(d["open_passes"],d["completed_passes"])
                d["completed_dribbles"]=round(.5*d["dribbles"])
                d["nonpenalty_xg"]=round(d["nonpenalty_shots"]*.12,5)
                d["nonpenalty_goals"]=0
                d["actions"]=sum(d[f] for f in ("passes","carries","dribbles","nonpenalty_shots","pressures","tackles","interceptions","blocks","clearances","recoveries"))
                parts.append(d)
            row=aggregate(parts);items.append(row);matches[k]=parts
            metas[k]=(f"{role} · {id_%100+1:02d}",team)
        raw_spec,_=role_fit(role,items)
        features=tuple(Feature(**{k:f[k] for k in ("name","group","weight","transform","clip_low","clip_high","center","scale_iqr")}) for f in raw_spec["features"])
        # Study same-role geometry entirely on synthetic observations.
        specs[role]=RoleSpec(role,features,len(items));cohort=[]
        for row in items:
            k=profile_key(row); raw,z=transform_row(row,raw_spec);name,team=metas[k]
            cohort.append(Profile(k,name,team,row["minutes"],row["matches_with_role"],tuple(raw),tuple(z)))
        cohort.sort(key=lambda p:p.key);profiles.extend(cohort)
        x=np.array([p.normalized for p in cohort])*np.sqrt(np.array([f.weight for f in features]))
        fitted=fit_pca(x);ids=np.array([p.key.player_id for p in cohort])
        diag=pca_diagnostics(x,fitted,ids,identity_samples(ids,ri))
        for p,point in zip(cohort,fitted.scores):pca[p.key]=point[:2].tolist()
        diagnostics[role]={"variance":diag["variance_2d"],"recall":diag["distinct_top5_recall_mean"],
                           "axes":diag["variance_ratio"][:2],"clusterStatus":"not_evaluated_demo"}
    return build_payload(profiles,specs,matches,pca,diagnostics,"demo")


def render(payload,path):
    source=(ROOT/"web"/"template.html").read_text(encoding="utf-8")
    if source.count("__PSE_PAYLOAD__")!=1:raise ValueError("Invalid dashboard template")
    # Keep one self-contained document, escape provider strings in JSON script content.
    data=json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(source.replace("__PSE_PAYLOAD__",data),encoding="utf-8")
    return path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("demo","private"),required=True)
    parser.add_argument("--phase1",type=Path,default=Path("output/phase1"))
    parser.add_argument("--phase2",type=Path,default=Path("output/phase2"))
    parser.add_argument("--phase4",type=Path,default=Path("output/phase4"))
    parser.add_argument("--phase5",type=Path,default=Path("output/phase5"))
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    payload=demo_payload() if args.mode=="demo" else private_payload(args.phase1,args.phase2,args.phase4,args.phase5)
    out=args.out or Path("docs/index.html" if args.mode=="demo" else "output/phase6/Player_Similarity_Engine_Private.html")
    if args.mode=="private" and out.resolve().is_relative_to((ROOT/"docs").resolve()):
        raise ValueError("Do not write private profiles into the GitHub Pages directory")
    print(render(payload,out))


if __name__=="__main__":main()
