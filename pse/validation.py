"""Phase 5: match/exposure and feature-weight sensitivity, train-only tournament diagnostics."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random

from .build import RATE_FEATURES
from .features import METRICS
from .prepare import FEATURE_FILE, load_phase1
from .similarity import SimilarityEngine, ProfileKey
from .source import REVISION, PARTITIONS, digest
from .style import feature_value, role_fit, transform_row, spearman, quantile

VERSION="0.5.0"
SEED=20261222
MIN_STRESS_MINUTES=180
MIN_STRESS_MATCHES=2
K=5
JOINT_TRIALS=20
WEIGHT_MULTIPLIERS=(0., .5, 1.5)
MIN_TRAIN_PROFILES=10
COUNTS=("actions",)+METRICS


@dataclass(frozen=True)
class Vector:
    key: ProfileKey
    z: tuple[float,...]


def profile_key(row):
    return ProfileKey(row["tournament"],int(row["team_id"]),int(row["player_id"]),row["role"])


def close(x,y,tol=1e-8):
    return math.isclose(x,y,abs_tol=tol,rel_tol=tol)


def aggregate(rows):
    """Sum actual exposure and events before computing rates and shares."""
    if not rows:
        raise ValueError("Empty match subset")
    key=profile_key(rows[0])
    match_ids={r["match_id"] for r in rows}
    if len(match_ids)!=len(rows) or any(profile_key(r)!=key for r in rows):
        raise ValueError("Mixed or duplicate match-role rows")
    exposure=math.fsum(float(r["exposure_seconds"]) for r in rows)
    if not math.isfinite(exposure) or exposure<=0:
        raise ValueError("Invalid match exposure")
    result={**key.as_dict(),"exposure_seconds":exposure,"minutes":exposure/60,
            "matches_with_role":len(rows)}
    for f in COUNTS:
        numbers=[float(r[f]) for r in rows]
        if any(not math.isfinite(x) or x<0 or (f!="nonpenalty_xg" and not x.is_integer()) for x in numbers):
            raise ValueError("Invalid event count")
        result[f]=math.fsum(numbers) if f=="nonpenalty_xg" else sum(int(x) for x in numbers)
    for f in RATE_FEATURES:
        result[f+"_per90"]=result[f]*5400/exposure
    return result


def frozen_vector(row,spec):
    values=[feature_value(row,f.name) for f in spec.features]
    if any(v is None for v in values):
        return None
    return Vector(profile_key(row),tuple(f.from_raw(v) for f,v in zip(spec.features,values)))


def load_inputs(phase1,phase2):
    phase1,phase2=Path(phase1),Path(phase2)
    report,eligible=load_phase1(phase1)
    engine=SimilarityEngine.load(phase2)
    spec=json.loads((phase2/"style_spec.json").read_text(encoding="utf-8"))
    if spec["phase1_features_sha256"]!=report["artifacts"][FEATURE_FILE]["sha256"]:
        raise ValueError("Phase 1/2 lineage mismatch")
    rows={profile_key(r):r for r in eligible}
    if set(rows)!=set(engine.by_key):
        raise ValueError("Eligible profile population mismatch")
    matches=defaultdict(list)
    seen=set()
    with (phase1/"player_match_role.csv").open(newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key=profile_key(row)
            mk=(key,int(row["match_id"]))
            if mk in seen:
                raise ValueError("Nonunique match-role identity")
            seen.add(mk)
            if key in rows:
                matches[key].append(row)
    if len(seen)!=report["artifacts"]["player_match_role.csv"]["rows"] or set(matches)!=set(rows):
        raise ValueError("Match-role population mismatch")
    for k,m in matches.items():
        m.sort(key=lambda r:int(r["match_id"]))
        combined=aggregate(m)
        original=rows[k]
        if (len(m)!=int(original["matches_with_role"]) or
            not close(combined["exposure_seconds"],float(original["exposure_seconds"]),1e-6) or
            any(not close(combined[f],float(original[f]),1e-8) for f in COUNTS)):
            raise ValueError("Match-role counts/exposure do not reconcile to profile")
        fitted=frozen_vector(combined,engine.specs[k.role])
        if fitted is None or any(not close(a,b,1e-7) for a,b in zip(fitted.z,engine.by_key[k].normalized)):
            raise ValueError("Reconstructed vector differs from Phase 2")
    hashes={f:report["artifacts"][f]["sha256"] for f in (FEATURE_FILE,"player_match_role.csv")}
    return engine,rows,matches,hashes


def ranking(q,candidates,weights,include_identity=False):
    """Exact weighted rank, one best profile per candidate identity."""
    scored=[]
    for c in candidates:
        if c.key.role!=q.key.role:
            raise ValueError("Cross-role ranking")
        if not include_identity and c.key.player_id==q.key.player_id:
            continue
        if not len(c.z)==len(q.z)==len(weights):
            raise ValueError("Dimension mismatch")
        distance2=math.fsum(w*(x-y)**2 for w,x,y in zip(weights,q.z,c.z))
        scored.append((distance2,c.key))
    result=[]; seen=set()
    for d2,key in sorted(scored):
        if key.player_id not in seen:
            seen.add(key.player_id)
            result.append((key,math.sqrt(d2)))
    return result


def compare(baseline,stressed,k=K):
    a=[x[0].player_id for x in baseline]
    b=[x[0].player_id for x in stressed]
    if set(a)!=set(b) or len(a)<k:
        raise ValueError("Ranking comparison requires matched eligible identity population")
    bpos={pid:i for i,pid in enumerate(b)}
    return {"top5_overlap":len(set(a[:k])&set(b[:k]))/k,
            "top1_retained":float(a[0]==b[0]),
            "baseline_top1_in_top5":float(a[0] in b[:k]),
            "rank_rho":spearman(list(range(len(a))),[bpos[pid] for pid in a])}


def summary(values):
    values=[v for v in values if v is not None]
    return {"n":len(values),"mean":round(math.fsum(values)/len(values),8) if values else None,
            "median":round(quantile(values,.5),8) if values else None,
            "p10":round(quantile(values,.1),8) if values else None,
            "p90":round(quantile(values,.9),8) if values else None}


def aggregate_metrics(records):
    return {f:summary(r[f] for r in records) for f in ("top5_overlap","top1_retained","baseline_top1_in_top5","rank_rho")}


def mean_metrics(records):
    if not records:
        return None
    return {f:math.fsum(r[f] for r in records if r[f] is not None)/sum(r[f] is not None for r in records)
            if any(r[f] is not None for r in records) else None
            for f in ("top5_overlap","top1_retained","baseline_top1_in_top5","rank_rho")}


def omission_variants(profile,match_rows,spec):
    variants=[]
    for i,removed in enumerate(match_rows):
        a=aggregate(match_rows[:i]+match_rows[i+1:])
        strict=a["minutes"]>=270 and a["matches_with_role"]>=3
        v=None
        if a["minutes"]<MIN_STRESS_MINUTES-1e-9 or a["matches_with_role"]<MIN_STRESS_MATCHES:
            reason="reduced_exposure"
        else:
            v=frozen_vector(a,spec)
            reason="valid" if v is not None else "missing_selected_share"
        variants.append({"match_id":int(removed["match_id"]),"minutes":a["minutes"],
                         "strict_eligible_exposure":strict,"reason":reason,"vector":v})
    return variants


def reweight(spec,group,multiplier):
    weights=[f.weight*(multiplier if f.group==group else 1.) for f in spec.features]
    total=math.fsum(weights)
    if total<=0:
        raise ValueError("Cannot remove all feature weight")
    return [w/total for w in weights]


def tournament_transfer(rows):
    """Fit feature selection/scaling on one tournament only; same-ID search is diagnostic."""
    results=[]; private=[]
    for role in sorted({k.role for k in rows}):
        for train in sorted(PARTITIONS):
            test=next(t for t in PARTITIONS if t!=train)
            a=[r for k,r in sorted(rows.items()) if k.role==role and k.tournament==train]
            b=[r for k,r in sorted(rows.items()) if k.role==role and k.tournament==test]
            b_ids={int(r["player_id"]) for r in b}
            repeat=[r for r in a if int(r["player_id"]) in b_ids]
            entry={"role":role,"train_tournament":train,"test_tournament":test,
                   "train_profiles":len(a),"test_profiles":len(b),"paired_query_profiles":len(repeat)}
            paired=[]
            if len(a)<MIN_TRAIN_PROFILES:
                entry.update(status="insufficient_training_profiles",tested=0)
            else:
                try:
                    spec,_=role_fit(role,a)
                except ValueError as exc:
                    # Only the expected selection gate can withhold the role.
                    if "fewer than three independent feature blocks" not in str(exc):
                        raise
                    entry.update(status="insufficient_feature_blocks",tested=0)
                else:
                    weights=[f["weight"] for f in spec["features"]]
                    tested=[]; missing=0
                    for row in b:
                        if any(feature_value(row,f["name"]) is None for f in spec["features"]):
                            missing+=1; continue
                        _,z=transform_row(row,spec); tested.append(Vector(profile_key(row),tuple(z)))
                    available_ids={v.key.player_id for v in tested}
                    for row in repeat:
                        k=profile_key(row)
                        if k.player_id not in available_ids:
                            continue
                        _,z=transform_row(row,spec)
                        ranked=ranking(Vector(k,tuple(z)),tested,weights,include_identity=True)
                        # Midrank for exact ties; top-k is deterministic canonical ranking.
                        at=next(i for i,(cand,_) in enumerate(ranked) if cand.player_id==k.player_id)
                        distance=ranked[at][1]; n=len(ranked)
                        nearer=sum(d<distance for _,d in ranked)
                        equal=sum(d==distance for _,d in ranked)
                        item={"role":role,"train_tournament":train,"test_tournament":test,
                              "player_id":k.player_id,"rank":at+1,"candidate_identities":n,
                              "midrank":nearer+(equal+1)/2,"distance":distance,
                              "top1":float(at==0),"top5":float(at<K),
                              "random_top1":1/n,"random_top5":min(K,n)/n}
                        paired.append(item); private.append(item)
                    entry.update(status="evaluated" if paired else "no_evaluable_repeat_identity",
                                 features=[f["name"] for f in spec["features"]],test_vectors=len(tested),
                                 test_profiles_missing_features=missing,tested=len(paired),
                                 paired_missing_target=len(repeat)-len(paired))
            entry["metrics"]={key:summary([p[key] for p in paired]) for key in
                              ("rank","midrank","top1","top5","random_top1","random_top5")}
            results.append(entry)
    return results,private


def build(engine,rows,matches,hashes):
    base={k:Vector(k,p.normalized) for k,p in engine.by_key.items()}
    cohorts={role:[base[p.key] for p in cohort] for role,cohort in engine.by_role.items()}
    weights={role:[f.weight for f in spec.features] for role,spec in engine.specs.items()}
    variants={k:omission_variants(engine.by_key[k],matches[k],engine.specs[k.role]) for k in sorted(base)}
    original={k:ranking(v,cohorts[k.role],weights[k.role]) for k,v in base.items()}
    # Verify the independent rank implementation against the production KNN.
    exact=True
    for k in base:
        expected=engine.neighbors(k,999)["neighbors"]
        exact &= ([x[0] for x in original[k]]==[profile_key(n["profile"]) for n in expected]
                  and all(close(d,n["distance"]) for (_,d),n in zip(original[k],expected)))
    by_query=defaultdict(list); by_strict=defaultdict(list); support=defaultdict(Counter)
    exclusions=Counter(); lomo_rows=[]; sensitive=defaultdict(list); ablated=defaultdict(list)
    for k in sorted(base):
        baseline=original[k]
        for v in variants[k]:
            exclusions[v["reason"]]+=1
            if v["vector"] is None:continue
            stressed=ranking(v["vector"],cohorts[k.role],weights[k.role])
            metrics=compare(baseline,stressed)
            by_query[k].append(metrics)
            if v["strict_eligible_exposure"]:by_strict[k].append(metrics)
            for key,_ in stressed[:K]:support[k][key.player_id]+=1
            lomo_rows.append({**k.as_dict(),"removed_match_id":v["match_id"],"remaining_minutes":v["minutes"],
                              "strict_eligible_exposure":v["strict_eligible_exposure"],**metrics})
        spec=engine.specs[k.role]
        for group in sorted({f.group for f in spec.features}):
            for multiplier in WEIGHT_MULTIPLIERS:
                stressed=ranking(base[k],cohorts[k.role],reweight(spec,group,multiplier))
                metrics=compare(baseline,stressed)
                (ablated if multiplier==0 else sensitive)[k].append({"group":group,"multiplier":multiplier,**metrics})
    # Two-sided independent profile omissions: compare on EXACTLY the same retained candidates.
    joint=defaultdict(list); joint_counts=Counter({f:0 for f in ("attempted_query_trials","eligible_query_trials","evaluated_query_trials","insufficient_candidates")})
    rng=random.Random(SEED)
    for trial in range(JOINT_TRIALS):
        perturbed={}
        for k in sorted(base):
            v=rng.choice(variants[k])
            if v["vector"] is not None:perturbed[k]=v["vector"]
        joint_counts["attempted_query_trials"]+=len(base)
        joint_counts["eligible_query_trials"]+=len(perturbed)
        for k in sorted(perturbed):
            available=[c for c in cohorts[k.role] if c.key in perturbed]
            orig=ranking(base[k],available,weights[k.role])
            if len(orig)<K:
                joint_counts["insufficient_candidates"]+=1; continue
            stressed=ranking(perturbed[k],[perturbed[c.key] for c in available],weights[k.role])
            joint[k].append({**compare(orig,stressed),"candidate_identities":len(orig),
                             "baseline_candidate_identities":len(original[k])})
            joint_counts["evaluated_query_trials"]+=1
    transfers,transfer_private=tournament_transfer(rows)
    query_rows=[]; neighbor_rows=[]
    for k in sorted(base):
        p=engine.by_key[k]
        row={**p.metadata(),"omission_attempts":len(variants[k]),"valid_omissions":len(by_query[k]),
             "strict_eligible_omissions":len(by_strict[k]),"joint_trials":len(joint[k])}
        for prefix,records in (("lomo",by_query[k]),("strict",by_strict[k]),("joint",joint[k]),
                               ("weight",sensitive[k]),("ablation",ablated[k])):
            metrics=mean_metrics(records)
            for f in ("top5_overlap","top1_retained","baseline_top1_in_top5","rank_rho"):
                row[prefix+"_"+f]=metrics[f] if metrics is not None else None
        query_rows.append(row)
        for i,(n,d) in enumerate(original[k][:K],1):
            candidate=engine.by_key[n]
            neighbor_rows.append({**k.as_dict(),"query_player":p.player,"rank":i,
                                  "candidate_tournament":n.tournament,"candidate_team_id":n.team_id,
                                  "candidate_player_id":n.player_id,"candidate_player":candidate.player,
                                  "candidate_team":candidate.team,"distance":d,
                                  "valid_query_omissions":len(by_query[k]),
                                  "top5_omission_support":support[k][n.player_id]/len(by_query[k]) if by_query[k] else None})
    def section(keys):
        return {"queries":len(keys),
                "lomo_profiles_with_valid_omission":sum(bool(by_query[k]) for k in keys),
                "strict_profiles_with_valid_omission":sum(bool(by_strict[k]) for k in keys),
                "lomo_valid_omissions":sum(len(by_query[k]) for k in keys),
                "strict_valid_omissions":sum(len(by_strict[k]) for k in keys),
                "joint_evaluated_trials":sum(len(joint[k]) for k in keys),
                "lomo":aggregate_metrics([m for k in keys if (m:=mean_metrics(by_query[k])) is not None]),
                "strict_lomo":aggregate_metrics([m for k in keys if (m:=mean_metrics(by_strict[k])) is not None]),
                "joint":aggregate_metrics([m for k in keys if (m:=mean_metrics(joint[k])) is not None]),
                "weight_perturbation":aggregate_metrics([mean_metrics(sensitive[k]) for k in keys]),
                "block_ablation":aggregate_metrics([mean_metrics(ablated[k]) for k in keys]),
                "joint_candidate_retention":summary([r["candidate_identities"]/r["baseline_candidate_identities"] for k in keys for r in joint[k]])}
    groups={role:section([k for k in sorted(base) if k.role==role]) for role in sorted(cohorts)}
    # Preserve group-specific sensitivity so an analyst can identify which
    # action block materially changes rankings rather than rely on a global mean.
    for role,role_section in groups.items():
        spec=engine.specs[role]
        group_sensitivity={}
        for group in sorted({f.group for f in spec.features}):
            group_sensitivity[group]={"features":[f.name for f in spec.features if f.group==group]}
            for label,multiplier in (("drop",0.),("half",.5),("one_and_half",1.5)):
                source=ablated if multiplier==0 else sensitive
                records=[r for k in sorted(base) if k.role==role for r in source[k]
                         if r["group"]==group and r["multiplier"]==multiplier]
                group_sensitivity[group][label]=aggregate_metrics(records)
        role_section["action_block_sensitivity"]=group_sensitivity
    strata={}
    for label,lo,hi in (("270_to_under_360",270,360),("360_to_under_450",360,450),("450_plus",450,float("inf"))):
        strata[label]=section([k for k in sorted(base) if lo<=engine.by_key[k].minutes<hi])
    transfer_metrics={f:summary([v[f] for v in transfer_private]) for f in ("rank","midrank","top1","top5","random_top1","random_top5")}
    checks={
        "phase1_phase2_match_lineage_verified":True,
        "eligible_match_records_reconciled":sum(map(len,matches.values()))==sum(len(v) for v in variants.values()),
        "exact_production_rank_reproduced":exact,
        "all_queries_evaluated":len(query_rows)==len(base),
        "omission_outcomes_reconcile":sum(exclusions.values())==sum(map(len,matches.values())),
        "lomo_valid_count_reconciles":exclusions["valid"]==len(lomo_rows),
        "strict_is_subset_of_relaxed":all(len(by_strict[k])<=len(by_query[k]) for k in base),
        "joint_trials_reconcile":joint_counts["eligible_query_trials"]==joint_counts["evaluated_query_trials"]+joint_counts["insufficient_candidates"],
        "weight_scenarios_complete":all(len(sensitive[k])==2*len({f.group for f in engine.specs[k.role].features}) and len(ablated[k])==len(sensitive[k])//2 for k in base),
        "group_sensitivity_population_reconciles":all(g[s]["top5_overlap"]["n"]==r["queries"] for r in groups.values() for g in r["action_block_sensitivity"].values() for s in ("drop","half","one_and_half")),
        "top5_support_bounded":all(n["top5_omission_support"] is None or 0<=n["top5_omission_support"]<=1 for n in neighbor_rows),
        "all_top5_candidates_different_identity":all(n["player_id"]!=n["candidate_player_id"] for n in neighbor_rows),
        "role_and_exposure_strata_reconcile":sum(v["queries"] for v in groups.values())==sum(v["queries"] for v in strata.values())==len(base),
        "cross_tournament_reference_disjoint":all(r["train_tournament"]!=r["test_tournament"] for r in transfers),
        "cross_tournament_results_reconcile":sum(r["tested"] for r in transfers)==len(transfer_private),
        "cross_tournament_rank_bounds":all(1<=r["rank"]<=r["candidate_identities"] and 1<=r["midrank"]<=r["candidate_identities"] for r in transfer_private),
        "stressed_metrics_bounded":all(0<=m[f]<=1 for data in (by_query,by_strict,joint,sensitive,ablated) for recs in data.values() for m in recs for f in ("top5_overlap","top1_retained","baseline_top1_in_top5")),
        "joint_candidate_pool_not_expanded":all(K<=r["candidate_identities"]<=r["baseline_candidate_identities"] for records in joint.values() for r in records),
        "cross_tournament_pair_accounting":all(r["tested"]<=r["paired_query_profiles"] and (r.get("paired_missing_target",0)+r["tested"]==r["paired_query_profiles"] if "paired_missing_target" in r else r["tested"]==0) for r in transfers),
    }
    # Count identity overlap separately from equivalent-role overlap.
    ids_by_t={t:{k.player_id for k in base if k.tournament==t} for t in PARTITIONS}
    shared=set.intersection(*ids_by_t.values())
    same_role_ids={k.player_id for k in base if any(j.player_id==k.player_id and j.role==k.role and j.tournament!=k.tournament for j in base)}
    report={"version":VERSION,"source_revision":REVISION,
            "scope":"Computational stability and identity-retrieval diagnostics, not tactical relevance or predictive validation.",
            "phase1_artifact_hashes":hashes,"phase2_artifact_hashes":dict(engine.source_hashes),
            "policy":{"k":K,"relaxed_omission_min_minutes":MIN_STRESS_MINUTES,"relaxed_omission_min_matches":MIN_STRESS_MATCHES,
                      "strict_omission_min_minutes":270,"strict_omission_min_matches":3,"joint_trials":JOINT_TRIALS,
                      "joint_seed":SEED,"group_weight_multipliers":list(WEIGHT_MULTIPLIERS),"transfer_min_train_profiles":MIN_TRAIN_PROFILES},
            "profiles":len(base),"unique_players":len({k.player_id for k in base}),
            "match_role_records":sum(map(len,matches.values())),"omission_attempts":sum(exclusions.values()),
            "omission_outcomes":dict(exclusions),"joint_counts":dict(joint_counts),
            "weight_perturbation_scenarios":sum(map(len,sensitive.values())),"block_ablation_scenarios":sum(map(len,ablated.values())),
            "overall":section(sorted(base)),"roles":groups,"exposure_strata":strata,
            "cross_tournament":{"identities_present_both_tournaments":len(shared),"identities_with_same_role_both":len(same_role_ids),
                                "paired_directional_queries":sum(r["paired_query_profiles"] for r in transfers),
                                "evaluated_directional_queries":len(transfer_private),"metrics":transfer_metrics,"directions":transfers},
            "checks":checks,"passed_checks":sum(checks.values()),"total_checks":len(checks),"status":"PASS" if all(checks.values()) else "FAIL"}
    return report,query_rows,neighbor_rows,lomo_rows,transfer_private


def write_csv(path,rows):
    with path.open("w",encoding="utf-8",newline="") as stream:
        if rows:
            w=csv.DictWriter(stream,fieldnames=list(rows[0]))
            w.writeheader();w.writerows(rows)


def write_outputs(out,result):
    report,*tables=result
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    names=("profile_stability.csv","neighbor_omission_support.csv","match_omission_trials.csv","cross_tournament_identity_trials.csv")
    for name,rows in zip(names,tables):
        write_csv(out/name,rows)
    report["private_artifact_hashes"]={n:digest(out/n) for n in names}
    (out/"validation_audit.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1",type=Path,default=Path("output/phase1"))
    parser.add_argument("--phase2",type=Path,default=Path("output/phase2"))
    parser.add_argument("--out",type=Path,default=Path("output/phase5"))
    args=parser.parse_args()
    result=build(*load_inputs(args.phase1,args.phase2))
    report=result[0]
    if report["status"]!="PASS":
        parser.exit(1,"Computational validation gate failed; outputs not published.\n")
    write_outputs(args.out,result)
    print(f'{report["passed_checks"]}/{report["total_checks"]} checks; {report["omission_attempts"]} omissions; {report["cross_tournament"]["evaluated_directional_queries"]} transfer diagnostics')
    for role,r in report["roles"].items():
        print(role,"LOMO",r["lomo"]["top5_overlap"]["mean"],"joint",r["joint"]["top5_overlap"]["mean"],"ablation",r["block_ablation"]["top5_overlap"]["mean"])


if __name__=="__main__":
    main()
