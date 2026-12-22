"""Aggregate exact-retrieval acceptance checks; no player identities are exported."""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import median

from .similarity import CandidateFilters, ProfileKey, SimilarityEngine, VERSION
from .source import REVISION


def key(row):
    return ProfileKey(**{f: row["profile"][f] for f in ("tournament","team_id","player_id","role")})


def oracle_distance(a,b,spec):
    # Independent formula: weighted coordinate differences with direct summation.
    return math.fsum((a.normalized[i]-b.normalized[i])**2 * f.weight
                     for i,f in enumerate(spec.features))


def same(a,b):
    return math.isclose(a,b,abs_tol=1e-10,rel_tol=1e-10)


def audit(engine):
    checks={name: True for name in (
        "full_exact_order","same_role_only","all_query_identity_profiles_excluded",
        "distinct_best_representatives","population_counts","top_k_prefix",
        "filter_before_deduplication","filter_independent_distance_and_score",
        "empty_candidate_response","distance_formula","symmetric_distance",
        "calibration_reference_matches_oracle","score_midrank_formula",
        "bounded_monotone_scores","feature_contributions_add_up",
        "group_contributions_add_up","contribution_shares_add_up","context_not_in_distance",
        "all_queries_have_five_distinct_candidates")}
    results={}
    query_count=0
    compared_rows=0
    for role,cohort in sorted(engine.by_role.items()):
        spec=engine.specs[role]
        reference=sorted(math.sqrt(oracle_distance(a,b,spec)) for a,b in combinations(cohort,2)
                         if a.key.player_id!=b.key.player_id)
        checks["calibration_reference_matches_oracle"] &= (
            len(reference)==len(engine.references[role]) and
            all(same(a,b) for a,b in zip(reference,engine.references[role])))
        closest=[]; scores=[]; counts=[]
        for q in cohort:
            query_count+=1
            base=sorted((oracle_distance(q,c,spec),c.key,c) for c in cohort if c.key.player_id!=q.key.player_id)
            full=engine.neighbors(q.key,len(cohort),CandidateFilters(distinct_players=False))
            unique=engine.neighbors(q.key,len(cohort))
            expected=list(dict.fromkeys(c.key.player_id for _,_,c in base))
            first_by_id={}
            for _,k,c in base:
                first_by_id.setdefault(k.player_id,k)
            rows=full["neighbors"]
            compared_rows+=len(rows)
            checks["full_exact_order"] &= [key(x) for x in rows]==[x[1] for x in base]
            checks["same_role_only"] &= all(key(x).role==role for x in rows)
            checks["all_query_identity_profiles_excluded"] &= all(key(x).player_id!=q.key.player_id for x in rows)
            checks["distinct_best_representatives"] &= [key(x) for x in unique["neighbors"]]==list(first_by_id.values())
            checks["population_counts"] &= full["available_profiles"]==len(base) and full["available_distinct_players"]==len(expected)
            checks["top_k_prefix"] &= engine.neighbors(q.key,5)["neighbors"]==unique["neighbors"][:5]
            checks["all_queries_have_five_distinct_candidates"] &= len(expected)>=5
            checks["empty_candidate_response"] &= engine.neighbors(q.key,5,CandidateFilters(team_ids=(99999999,)))["returned"]==0
            by_key={key(row):row for row in rows}
            checks["bounded_monotone_scores"] &= (all(0<=row["closeness_percentile"]<=100 for row in rows)
                and all(a["closeness_percentile"]>=b["closeness_percentile"] for a,b in zip(rows,rows[1:])))
            for d2,k,c in base:
                row=by_key[k]
                distance=math.sqrt(d2)
                checks["distance_formula"] &= same(row["distance"],distance) and same(row["squared_distance"],d2)
                checks["symmetric_distance"] &= same(d2,oracle_distance(c,q,spec))
                left,right=bisect_left(reference,distance),bisect_right(reference,distance)
                score=100*(len(reference)-right+0.5*(right-left))/len(reference)
                checks["score_midrank_formula"] &= same(score,row["closeness_percentile"])
                features=row["explanation"]["features"]; groups=row["explanation"]["groups"]
                checks["feature_contributions_add_up"] &= same(sum(f["squared_contribution"] for f in features),d2)
                checks["group_contributions_add_up"] &= same(sum(g["squared_contribution"] for g in groups),d2)
                checks["contribution_shares_add_up"] &= (
                    all(x["difference_share_pct"] is None for x in features+groups) if d2==0 else
                    same(sum(f["difference_share_pct"] for f in features),100) and
                    same(sum(g["difference_share_pct"] for g in groups),100))
                checks["context_not_in_distance"] &= (
                    [f["feature"] for f in features]==[f.name for f in spec.features] and
                    row["performance_context"]==dict(engine.context.get(k,{})))
            other="world-cup" if q.key.tournament=="euro-2024" else "euro-2024"
            # Exercise tournament, team and minutes constraints together and separately.
            for f in (CandidateFilters(tournaments=(other,),min_minutes=350),
                      CandidateFilters(team_ids=(q.key.team_id,),min_minutes=300)):
                filtered=engine.neighbors(q.key,len(cohort),f)
                exp={}
                eligible=[(k,c) for _,k,c in base if
                          (not f.tournaments or k.tournament in f.tournaments) and
                          (not f.team_ids or k.team_id in f.team_ids) and c.minutes>=f.min_minutes]
                for k,c in eligible:
                    exp.setdefault(k.player_id,k)
                checks["filter_before_deduplication"] &= (
                    [key(x) for x in filtered["neighbors"]]==list(exp.values()) and
                    filtered["available_profiles"]==len(eligible) and filtered["available_distinct_players"]==len(exp))
                checks["filter_independent_distance_and_score"] &= all(
                    same(x["distance"],by_key[key(x)]["distance"]) and
                    same(x["closeness_percentile"],by_key[key(x)]["closeness_percentile"])
                    for x in filtered["neighbors"])
            counts.append(len(expected))
            closest.append(unique["neighbors"][0]["distance"])
            scores.append(unique["neighbors"][0]["closeness_percentile"])
        results[role]={"profiles":len(cohort),"reference_pairs":len(reference),
                       "distinct_candidates_min":min(counts),"distinct_candidates_max":max(counts),
                       "nearest_distance_median":round(median(closest),6),
                       "nearest_closeness_percentile_median":round(median(scores),6)}
    passed=sum(checks.values())
    return {"version":VERSION,"source_revision":REVISION,"status":"PASS" if all(checks.values()) else "FAIL",
            "scope":"Computational correctness on a frozen historical sample; not football validity or transfer prediction.",
            "phase2_artifact_hashes":dict(engine.source_hashes),"queries_evaluated":query_count,
            "unique_player_ids":len({p.key.player_id for p in engine.profiles}),
            "directed_candidate_pairs_checked":compared_rows,
            "passed_checks":passed,"total_checks":len(checks),"checks":checks,"roles":results}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase2",type=Path,default=Path("output/phase2"))
    parser.add_argument("--out",type=Path,default=Path("output/phase3"))
    args=parser.parse_args()
    report=audit(SimilarityEngine.load(args.phase2))
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"retrieval_audit.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(f'{report["passed_checks"]}/{report["total_checks"]} checks; {report["queries_evaluated"]} queries; {report["directed_candidate_pairs_checked"]} directed pairs')
    if report["status"]!="PASS":
        raise SystemExit(1)


if __name__=="__main__":
    main()
