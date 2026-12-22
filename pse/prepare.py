"""Phase 2: fit role-specific feature specifications and export private vectors."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import tempfile

from .source import REVISION, digest
from .style import (ROLE_GROUPS, PERFORMANCE, SHARES, CORRELATION_LIMIT, CLIP_LOW, CLIP_HIGH,
                    MIN_UNIQUE, MAX_TIE_SHARE, role_fit, transform_row, numeric, quantile, spearman)

PROFILE_KEY=("tournament","team_id","player_id","role")
METADATA=PROFILE_KEY+("player","team","minutes","matches_with_role")
FEATURE_FILE="player_tournament_role.csv"
OUTPUTS=("style_spec.json","style_vectors.json","performance_context.csv")


def key(row):
    return tuple(str(row[k]) for k in PROFILE_KEY)


def write_json(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")


def truth(value):
    if value not in ("True","False"):
        raise ValueError(f"Unexpected boolean flag: {value}")
    return value=="True"


def load_phase1(path):
    report=json.loads((path/"quality_report.json").read_text(encoding="utf-8"))
    if report["status"]!="PASS" or report["revision"]!=REVISION or not report["checks"] or not all(v is True for v in report["checks"].values()):
        raise ValueError("Phase 1 did not pass the pinned-source quality gate")
    if report["grain"]!=list(PROFILE_KEY):
        raise ValueError("Unexpected upstream profile grain")
    for filename in (FEATURE_FILE,"player_match_role.csv"):
        if digest(path/filename)!=report["artifacts"][filename]["sha256"]:
            raise ValueError(f"Phase 1 export hash mismatch: {filename}")
    with (path/FEATURE_FILE).open(newline="",encoding="utf-8") as f:
        rows=list(csv.DictReader(f))
    if len(rows)!=report["profiles"] or len(rows)!=report["artifacts"][FEATURE_FILE]["rows"]:
        raise ValueError("Unexpected profile count")
    if len({key(r) for r in rows})!=len(rows):
        raise ValueError("Nonunique profile key")
    eligible=[r for r in rows if truth(r["eligible_cohort"])]
    if len(eligible)!=report["eligible_profiles"]:
        raise ValueError("Unexpected eligibility count")
    rule=report["eligibility"]
    counts=Counter(r["role"] for r in rows if truth(r["eligible_exposure"]))
    for r in rows:
        minutes=numeric(r["minutes"])
        exposure=numeric(r["exposure_seconds"])
        if minutes is None or minutes<=0 or exposure is None or not math.isclose(minutes,exposure/60,abs_tol=1e-5):
            raise ValueError("Invalid phase 1 exposure")
        expected_exposure=r["role"]!="GK" and exposure>=rule["min_role_minutes"]*60-1e-3 and int(r["matches_with_role"])>=rule["min_matches_with_role"]
        if truth(r["eligible_exposure"])!=expected_exposure:
            raise ValueError("Eligibility flag contradicts exposure rule")
        expected=truth(r["eligible_exposure"]) and counts[r["role"]]>=rule["min_pooled_role_cohort"]
        if truth(r["eligible_cohort"])!=expected:
            raise ValueError("Cohort flag contradicts reference rule")
        for field in report["feature_columns"]:
            val=numeric(r[field])
            if field.endswith("_pct") and val is not None and val>100:
                raise ValueError("Percentage outside domain")
            if field.endswith("_per90") and val is None:
                raise ValueError("Missing upstream rate")
    return report, sorted(eligible,key=key)


def prepare(phase1:Path,out:Path):
    report,rows=load_phase1(phase1)
    cohorts=defaultdict(list)
    for row in rows:
        cohorts[row["role"]].append(row)
    if set(cohorts)!=set(ROLE_GROUPS):
        raise ValueError("Unexpected role coverage; review candidate configuration")
    specs,audits={},{}
    for role,cohort in sorted(cohorts.items()):
        specs[role],audits[role]=role_fit(role,cohort)
        audits[role]["performance_context_missing"]={f:sum(numeric(r[f]) is None for r in cohort) for f in PERFORMANCE}
    spec_doc={
        "version":"0.2.0","reference":"fixed pooled World Cup 2022 and Euro 2024 eligible role cohorts",
        "source_revision":REVISION,"phase1_features_sha256":report["artifacts"][FEATURE_FILE]["sha256"],
        "key":list(PROFILE_KEY),"style_definition":"observed event activity; not a talent or success prediction",
        "scaling":"log1p rates / raw share; clip empirical transformed q05–q95; subtract clipped median; divide by clipped IQR",
        "quantile":"linear interpolation (type 7)","correlation":{"method":"Spearman midranks on raw complete candidates","absolute_limit":CORRELATION_LIMIT},
        "selection_policy":{"min_unique":MIN_UNIQUE,"max_tie_share":MAX_TIE_SHARE,"complete_coverage":True,
                            "clip_quantiles":[CLIP_LOW,CLIP_HIGH],"max_features_per_group":2,"feature_cap":"min(8,max(4,n//4))"},
        "shares":{k:{"numerator":v[0],"denominator":v[1],"min_denominator":v[2]} for k,v in SHARES.items()},
        "performance_context_fields":list(PERFORMANCE),"roles":specs,
        "distance_contract":"For future same-role search, weighted Euclidean distance on aligned normalized dimensions; weights sum to 1. No cross-role distance.",
    }
    vectors=[]
    perf=[]
    for row in rows:
        meta={k:row[k] for k in METADATA}
        for f in ("team_id","player_id","matches_with_role"):
            meta[f]=int(meta[f])
        meta["minutes"]=float(meta["minutes"])
        raw,normalized=transform_row(row,specs[row["role"]])
        vectors.append({**meta,"raw":raw,"normalized":normalized})
        perf.append({**meta,**{f:numeric(row[f]) for f in PERFORMANCE},
                     **{f:int(row[f]) for f in ("passes","open_passes","dribbles","nonpenalty_shots")}})
    # Post-transform diagnostics on the same frozen reference profiles.
    for role, spec in specs.items():
        cols=list(zip(*(v["normalized"] for v in vectors if v["role"]==role)))
        audits[role]["normalized_stats"]={f["name"]:{
            "min":min(col),"max":max(col),"median":quantile(col,.5),
            "iqr":quantile(col,.75)-quantile(col,.25)}
            for f,col in zip(spec["features"],cols)}
        audits[role]["max_normalized_abs_rho"]=max(abs(spearman(a,b)) for i,a in enumerate(cols) for b in cols[:i])
    selected={r:[f["name"] for f in s["features"]] for r,s in specs.items()}
    checks={
        "upstream_hashes_and_gate":True,
        "unique_input_profile_keys":True,
        "all_eligible_profiles_retained":len(vectors)==report["eligible_profiles"]==len(rows),
        "eligible_unique_players_reconcile":len({v["player_id"] for v in vectors})==report["eligible_unique_player_ids"],
        "six_configured_role_cohorts":set(specs)==set(ROLE_GROUPS),
        "no_goalkeeper_or_undersized_role":all(s["reference_profiles"]>=10 and r not in {"GK","AM"} for r,s in specs.items()),
        "same_role_vector_dimensions":all(len(v["raw"])==len(v["normalized"])==len(specs[v["role"]]["features"]) for v in vectors),
        "all_style_values_finite":all(math.isfinite(x) for v in vectors for x in v["raw"]+v["normalized"]),
        "selected_style_complete":all(audits[r]["candidate_stats"][f]["missing"]==0 for r,fs in selected.items() for f in fs),
        "no_explicit_performance_metrics_in_style":not (set(PERFORMANCE)&{f for fs in selected.values() for f in fs}),
        "correlation_limit_respected":all(a["max_selected_abs_rho"]<CORRELATION_LIMIT for a in audits.values()),
        "normalized_reference_median_zero":all(math.isclose(v["median"],0,abs_tol=1e-10) for a in audits.values() for v in a["normalized_stats"].values()),
        "normalized_reference_iqr_one":all(math.isclose(v["iqr"],1,abs_tol=1e-10) for a in audits.values() for v in a["normalized_stats"].values()),
        "normalized_correlation_limit_respected":all(a["max_normalized_abs_rho"]<CORRELATION_LIMIT for a in audits.values()),
        "positive_frozen_scales":all(f["scale_iqr"]>0 and f["clip_low"]<f["clip_high"] for s in specs.values() for f in s["features"]),
        "dimension_cap_respected":all(len(s["features"])<=audits[r]["feature_cap"] for r,s in specs.items()),
        "at_least_three_blocks_per_role":all(len(a["groups_retained"])>=3 for a in audits.values()),
        "positive_unit_sum_weights":all(all(f["weight"]>0 for f in s["features"]) and math.isclose(sum(f["weight"] for f in s["features"]),1.,abs_tol=1e-12) for s in specs.values()),
        "equal_total_weight_per_retained_block":all(all(math.isclose(sum(f["weight"] for f in s["features"] if f["group"]==g),1/len(audits[r]["groups_retained"]),abs_tol=1e-12) for g in audits[r]["groups_retained"]) for r,s in specs.items()),
        "separate_context_key_alignment":[key(v) for v in vectors]==[key(p) for p in perf],
        "context_nulls_preserved":all(sum(p[f] is None for p in perf)==sum(a["performance_context_missing"][f] for a in audits.values()) for f in PERFORMANCE),
        "unique_output_keys":len({key(v) for v in vectors})==len(vectors),
    }
    # Re-transform a deliberately filtered subset with the frozen reference.
    # This proves filters do not refit quantiles, weights or selected features.
    by_key={key(v):v for v in vectors}
    filtered=[r for r in rows if r["tournament"]=="euro-2024"]
    checks["filtered_subset_transform_invariant"]=bool(filtered) and all(
        transform_row(r,specs[r["role"]])[1]==by_key[key(r)]["normalized"] for r in filtered)
    if not all(checks.values()):
        raise RuntimeError(json.dumps({"checks":checks},indent=2))
    quality={"version":"0.2.0","status":"PASS","source_revision":REVISION,
             "phase1_artifacts":report["artifacts"],"profiles":len(vectors),
             "unique_player_ids":len({v["player_id"] for v in vectors}),"checks":checks,
             "passed_checks":sum(checks.values()),"total_checks":len(checks),
             "role_specs":specs,"role_audits":audits,
             "excluded_roles":{"GK":"feature family does not cover goalkeeping","AM":"nine exposure-qualified profiles, below ten"},
             "performance_missing":{f:sum(p[f] is None for p in perf) for f in PERFORMANCE},
             "warnings":[
                 "Historical national-team sample; context and selection effects remain. No competition-strength or possession adjustment.",
                 "CM and other small role cohorts have especially uncertain correlations and scalers.",
                 "Some observed style action rates depend on execution (e.g. completed progressive passes); explicit outcome/efficiency metrics are separated, not a fully isolated latent style.",
                 "No unsupervised nearest-neighbour retrieval, clustering or external football validation is claimed in this phase.",
             ]}
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as folder:
        tmp=Path(folder)
        write_json(tmp/OUTPUTS[0],spec_doc)
        write_json(tmp/OUTPUTS[1],{"version":"0.2.0","spec_sha256":digest(tmp/OUTPUTS[0]),"profiles":vectors})
        with (tmp/OUTPUTS[2]).open("w",encoding="utf-8",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(perf[0]))
            writer.writeheader()
            writer.writerows(perf)
        quality["artifacts"]={name:{"sha256":digest(tmp/name),"bytes":(tmp/name).stat().st_size} for name in OUTPUTS}
        write_json(tmp/"quality_report.json",quality)
        for name in (*OUTPUTS,"quality_report.json"):
            (tmp/name).replace(out/name)
    return quality


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1",type=Path,default=Path("output/phase1"))
    parser.add_argument("--out",type=Path,default=Path("output/phase2"))
    args=parser.parse_args()
    q=prepare(args.phase1,args.out)
    print(json.dumps({"status":q["status"],"profiles":q["profiles"],"unique_players":q["unique_player_ids"],
                      "quality":f'{q["passed_checks"]}/{q["total_checks"]}',
                      "roles":{r:{"n":s["reference_profiles"],"features":[f["name"] for f in s["features"]]} for r,s in q["role_specs"].items()}},indent=2))


if __name__=="__main__":
    main()
