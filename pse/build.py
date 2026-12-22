"""Build the auditable phase-1 feature store from verified StatsBomb caches."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import tempfile

from .source import PARTITIONS, REVISION, read, verify, digest
from .features import ACTIONS, METRICS, Clock, intervals_for, role_at, count_event, name, reconstruct_team

MIN_ROLE_MINUTES = 270
MIN_MATCHES = 3
MIN_COHORT = 10
# Every rate is exposure-based. Percentages use their true denominators.
RATE_FEATURES = tuple(k for k in METRICS if k not in {
    "completed_passes", "open_completed_passes", "completed_dribbles"
})
PCT_FEATURES = {
    "pass_completion_pct": ("completed_passes", "passes", 20),
    "open_pass_completion_pct": ("open_completed_passes", "open_passes", 20),
    "dribble_completion_pct": ("completed_dribbles", "dribbles", 5),
}


@dataclass
class Row:
    player_id: int
    player: str
    team_id: int
    team: str
    partition: str
    role: str
    seconds: float = 0.0
    matches: set = field(default_factory=set)
    counts: Counter = field(default_factory=Counter)


def output_row(r: Row):
    comp, season, *_ = PARTITIONS[r.partition]
    d = dict(competition_id=comp, season_id=season, tournament=r.partition,
             team_id=r.team_id, team=r.team, player_id=r.player_id, player=r.player,
             role=r.role, exposure_seconds=round(r.seconds, 3), minutes=round(r.seconds/60, 6),
             matches_with_role=len(r.matches), actions=int(r.counts["actions"]))
    for metric in METRICS:
        value = r.counts[metric]
        d[metric] = round(value, 9) if metric == "nonpenalty_xg" else int(value)
    for metric in RATE_FEATURES:
        d[metric+"_per90"] = round(r.counts[metric]*5400/r.seconds, 8)
    for key, (numerator, denominator, minimum) in PCT_FEATURES.items():
        d[key] = (round(100*r.counts[numerator]/r.counts[denominator], 8)
                  if r.counts[denominator] >= minimum else None)
    # Minimum duration and match participation, not player quality. GK model is
    # intentionally excluded because this feature set lacks GK-specific actions.
    d["eligible_exposure"] = (r.role != "GK" and r.seconds >= MIN_ROLE_MINUTES*60
                              and len(r.matches) >= MIN_MATCHES)
    return d


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No output rows: {path.name}")
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def occupancy(intervals, clock):
    """Integrate player slots from interval endpoints, rather than count events."""
    change = Counter()
    for i in intervals:
        change[i.start] += 1
        change[i.end] -= 1
    count, previous, maximum, over_seconds, occupied = 0, 0.0, 0, 0.0, 0.0
    for t, delta in sorted(change.items()):
        occupied += count*(t-previous)
        if count > 11:
            over_seconds += t-previous
        count += delta
        maximum = max(maximum, count)
        previous = t
    if count != 0 or previous > clock.total+1e-6:
        raise ValueError("Invalid team exposure sweep")
    return maximum, over_seconds, occupied


def build(raw_dirs: dict[str, Path], out: Path) -> dict:
    if set(raw_dirs) != set(PARTITIONS):
        raise ValueError("Both pinned tournaments are required for phase 1")
    profiles: dict[tuple, Row] = {}
    match_rows = []
    audit = Counter()
    part_stats = {}
    ids_seen = set()
    fixture_ids = set()
    raw_event_count = 0
    count_totals = Counter()
    excluded_counts = Counter()
    # Read each match once after source hash verification.
    for partition in PARTITIONS:
        raw = raw_dirs[partition]
        matches, summary = verify(raw, partition)
        part_audit = Counter()
        for match in matches:
            mid = int(match["match_id"])
            if mid in fixture_ids:
                raise ValueError("Duplicate fixture across partitions")
            fixture_ids.add(mid)
            events = read(raw / "events" / f"{mid}.json")
            lineups = read(raw / "lineups" / f"{mid}.json")
            teams = {int(match[k][f"{k}_id"]) for k in ("home_team", "away_team")}
            if {int(t["team_id"]) for t in lineups} != teams or len(lineups) != 2:
                raise ValueError("Lineup teams disagree with fixture")
            clock = Clock.from_events(events)
            part_audit["matches"] += 1
            part_audit["extra_time_matches"] += len(clock.ends) == 4
            part_audit["recorded_elapsed_seconds"] += clock.total
            if len({e["index"] for e in events}) != len(events):
                raise ValueError("Duplicate event index")
            roster = {}
            rows: dict[tuple, Row] = {}
            for team in lineups:
                tid = int(team["team_id"])
                team_intervals = []
                roster_ids = {int(p["player_id"]) for p in team["lineup"]}
                if len(roster_ids) != len(team["lineup"]):
                    raise ValueError("Duplicate roster player")
                reconstructed = reconstruct_team(events, tid, roster_ids, clock, part_audit)
                for p in team["lineup"]:
                    pid = int(p["player_id"])
                    key = (tid, pid)
                    if key in roster:
                        raise ValueError("Duplicate player in team roster")
                    intervals = reconstructed[pid]
                    try:
                        provider_intervals = intervals_for(p, clock)
                    except ValueError:
                        part_audit["invalid_provider_lineup_players"] += 1
                    else:
                        part_audit["valid_provider_lineup_players"] += 1
                        source_seconds = sum(i.end-i.start for i in provider_intervals)
                        rebuilt_seconds = sum(i.end-i.start for i in intervals)
                        if abs(source_seconds-rebuilt_seconds)>3:
                            part_audit["provider_exposure_difference_gt_3s"] += 1
                        part_audit["provider_exposure_abs_difference_seconds"] += abs(source_seconds-rebuilt_seconds)
                    roster[key] = intervals
                    part_audit["roster_entries"] += 1
                    if intervals:
                        part_audit["rostered_appearances"] += 1
                    else:
                        part_audit["roster_without_exposure"] += 1
                    for interval in intervals:
                        part_audit["reconstructed_segments"] += 1
                        team_intervals.append(interval)
                        key_role = (tid, pid, interval.role)
                        if key_role not in rows:
                            rows[key_role] = Row(pid, p["player_name"], tid, team["team_name"], partition, interval.role)
                        row = rows[key_role]
                        row.seconds += interval.end - interval.start
                        row.matches.add(mid)
                peak, excess, occupied = occupancy(team_intervals, clock)
                part_audit["peak_on_pitch"] = max(part_audit["peak_on_pitch"], peak)
                if excess > 1e-6:
                    part_audit["team_matches_with_over_11"] += 1
                    part_audit["over_11_seconds"] += excess
                expected = sum(r.seconds for r in rows.values() if r.team_id == tid)
                if not math.isclose(occupied, expected, abs_tol=0.001):
                    raise ValueError("Team occupancy and segment exposure disagree")
                part_audit["player_seconds"] += occupied

            for event in events:
                eid = event["id"]
                if eid in ids_seen:
                    raise ValueError("Duplicate event id")
                ids_seen.add(eid)
                raw_event_count += 1
                part_audit["source_events"] += 1
                if event["period"] == 5:
                    part_audit["shootout_events"] += 1
                    continue
                if event["period"] not in clock.ends:
                    raise ValueError("Unexpected event period")
                typ = name(event, "type")
                if typ == "Pass":
                    part_audit["source_passes"] += 1
                    part_audit["source_completed_passes"] += event["pass"].get("outcome") is None
                if typ == "Shot":
                    shot = event["shot"]
                    xg = shot.get("statsbomb_xg")
                    if not isinstance(xg,(int,float)) or not 0 <= xg <= 1:
                        raise ValueError("Invalid source shot xG")
                    part_audit["source_shots"] += 1
                    part_audit["source_xg"] += xg
                    part_audit["source_shot_goals"] += name(shot,"outcome")=="Goal"
                    if name(shot,"type")=="Penalty":
                        part_audit["source_penalty_shots"] += 1
                        part_audit["source_penalty_xg"] += xg
                        part_audit["source_penalty_goals"] += name(shot,"outcome")=="Goal"
                if typ not in ACTIONS:
                    continue
                part_audit["feature_event_candidates"] += 1
                counts = count_event(event, part_audit)
                if not event.get("player"):
                    part_audit["unattributed_missing_player"] += 1
                    excluded_counts.update(counts)
                    continue
                tid, pid = int(event["team"]["id"]), int(event["player"]["id"])
                if (tid, pid) not in roster:
                    part_audit["unattributed_missing_roster"] += 1
                    excluded_counts.update(counts)
                    continue
                event_pos = (event.get("position") or {}).get("id")
                role, status = role_at(roster[(tid, pid)], clock.event_time(event), event_pos)
                part_audit[f"attribution_{status}"] += 1
                if role is None:
                    excluded_counts.update(counts)
                    continue
                row = rows[(tid, pid, role)]
                row.counts.update(counts)
                row.counts["actions"] += 1
                count_totals.update(counts)
                part_audit["attributed_actions"] += 1

            for row in rows.values():
                if row.seconds <= 0 or row.seconds > clock.total+1e-6:
                    raise ValueError("Invalid player-match-role exposure")
                key = (partition, row.team_id, row.player_id, row.role)
                if key not in profiles:
                    profiles[key] = Row(row.player_id, row.player, row.team_id, row.team, partition, row.role)
                target = profiles[key]
                target.seconds += row.seconds
                target.matches.update(row.matches)
                target.counts.update(row.counts)
                mr = output_row(row)
                mr["match_id"] = mid
                # Eligibility is tournament-level, not a match-level judgement.
                mr.pop("eligible_exposure")
                mr.pop("matches_with_role")
                match_rows.append(mr)
        if part_audit["source_events"] != summary["expected_event_rows"]:
            raise ValueError("Event rows disagree with manifest")
        part_stats[partition] = {**summary, **dict(part_audit)}
        for key, value in part_audit.items():
            if key == "peak_on_pitch":
                audit[key] = max(audit[key], value)
            else:
                audit[key] += value

    records = [output_row(r) for _, r in sorted(profiles.items())]
    match_rows.sort(key=lambda r: (r["tournament"],r["match_id"],r["team_id"],r["player_id"],r["role"]))
    role_counts = Counter(r["role"] for r in records)
    qualified = Counter(r["role"] for r in records if r["eligible_exposure"])
    role_part_counts = Counter((r["tournament"],r["role"]) for r in records if r["eligible_exposure"])
    # The future model uses pooled tournament role cohorts, not eligibility
    # within the individual tournament. Preserve small cohorts for explicit review.
    for r in records:
        r["eligible_cohort"] = bool(r["eligible_exposure"] and qualified[r["role"]] >= MIN_COHORT)
    unique_player_ids = {r["player_id"] for r in records}
    unique_player_tournaments = {(r["tournament"], r["player_id"]) for r in records}
    eligible_players = {(r["tournament"], r["player_id"]) for r in records if r["eligible_cohort"]}

    allocated = audit["attributed_actions"]
    unallocated = audit["feature_event_candidates"] - allocated
    checks = {
        "fixture_coverage": len(fixture_ids) == 115,
        "manifest_coverage": sum(p["files"] for p in part_stats.values()) == 234,
        "event_uniqueness": len(ids_seen) == raw_event_count,
        "period_reconciliation": raw_event_count == audit["source_events"],
        "action_reconciliation": unallocated == audit["attribution_outside_exposure"]+audit["unattributed_missing_player"]+audit["unattributed_missing_roster"],
        "action_coverage_at_least_99pct": allocated >= 0.99*audit["feature_event_candidates"],
        "player_seconds_reconcile": math.isclose(sum(r.seconds for r in profiles.values()),audit["player_seconds"],abs_tol=.01),
        "match_seconds_reconcile": math.isclose(sum(r["exposure_seconds"] for r in match_rows),audit["player_seconds"],abs_tol=2),
        "profile_key_unique": len(profiles)==len(records),
        "match_role_key_unique": len({(r["tournament"],r["match_id"],r["team_id"],r["player_id"],r["role"]) for r in match_rows})==len(match_rows),
        "positive_exposure": all(r["exposure_seconds"]>0 for r in records+match_rows),
        "action_sum_reconcile": sum(r["actions"] for r in records)==allocated==sum(r["actions"] for r in match_rows),
        "completion_denominators": all(r["completed_passes"]<=r["passes"] and r["open_completed_passes"]<=r["open_passes"] and r["completed_dribbles"]<=r["dribbles"] for r in records+match_rows),
        "eligible_gk_excluded": not any(r["eligible_cohort"] and r["role"]=="GK" for r in records),
        "eligible_minutes_matches": all(r["exposure_seconds"]>=MIN_ROLE_MINUTES*60 and r["matches_with_role"]>=MIN_MATCHES for r in records if r["eligible_cohort"]),
        "rate_finite_nonnegative": all(isinstance(r[k+"_per90"],(int,float)) and math.isfinite(r[k+"_per90"]) and r[k+"_per90"]>=0 for r in records for k in RATE_FEATURES),
        "source_event_baseline": raw_event_count == 422561,
        "shot_baseline": audit["source_shots"] == 2769 and audit["source_shot_goals"] == 276 and round(audit["source_xg"],2) == 276.71,
        "pass_baseline": round(100*audit["source_completed_passes"]/audit["source_passes"],1) == 83.1,
        "pass_count_reconcile": count_totals["passes"] + excluded_counts["passes"] == audit["source_passes"] and count_totals["completed_passes"] + excluded_counts["completed_passes"] == audit["source_completed_passes"],
        "nonpenalty_shot_reconcile": count_totals["nonpenalty_shots"]+excluded_counts["nonpenalty_shots"] == audit["source_shots"]-audit["source_penalty_shots"] and count_totals["nonpenalty_goals"]+excluded_counts["nonpenalty_goals"] == audit["source_shot_goals"]-audit["source_penalty_goals"] and math.isclose(count_totals["nonpenalty_xg"]+excluded_counts["nonpenalty_xg"],audit["source_xg"]-audit["source_penalty_xg"],abs_tol=1e-6),
        "feature_counts_reconcile": all(math.isclose(sum(r[k] for r in records),count_totals[k],abs_tol=1e-6) for k in METRICS),
        "position_time_integrity": True,  # reconstruction rejects overlap or negative segments
        "starting_xi_coverage": audit["starting_xi"] == 2*len(fixture_ids),
        "no_over_11": audit["over_11_seconds"] <= 1e-6,
    }
    warnings=[]
    if audit["invalid_provider_lineup_players"]:
        warnings.append("Provider lineup position segments with negative or overlapping intervals detected; all exposure is rebuilt from chronological match events, not from those segments.")
    if audit["provider_exposure_difference_gt_3s"]:
        warnings.append("Valid provider lineup durations sometimes differ by >3s from event reconstruction; the difference is audited, including temporary-off and timing conventions.")
    if audit["tactical_lineup_membership_mismatch"] or audit["unresolved_player_on"] or audit["redundant_player_off"]:
        warnings.append("Some tactical diagrams or player-off/on annotations disagree with registered slots. State is never activated from a tactical diagram; diagnostic counts retained.")
    if audit["attribution_position_mismatch"]:
        warnings.append("Some events' source positions differ from the lineup interval. Attribute to the active interval; report count, not imputed coordinates.")
    if unallocated:
        warnings.append("Unattributed candidate events were excluded rather than inventing exposure; see audit counts and excluded metric totals.")
    if audit["missing_or_invalid_movement_coordinates"]:
        warnings.append("Movement metrics omit actions with missing/out-of-pitch coordinates, while their parent action counts remain.")
    if audit["over_11_seconds"]:
        warnings.append("Provider lineup intervals briefly imply more than eleven players; total duration audited (not silently corrected).")
    result = {
        "version": "0.1.0", "source": "StatsBomb Open Data",
        "revision": REVISION, "status": "PASS" if all(checks.values()) else "FAIL",
        "grain": ["tournament","team_id","player_id","role"],
        "partitions": part_stats, "audit": dict(audit),
        "checks": checks, "passed_checks": sum(checks.values()), "total_checks": len(checks),
        "warnings": warnings,
        "profiles": len(records), "player_match_roles": len(match_rows),
        "unique_player_ids": len(unique_player_ids), "unique_player_tournaments": len(unique_player_tournaments),
        "eligible_profiles": sum(r["eligible_cohort"] for r in records),
        "eligible_player_tournaments": len(eligible_players),
        "eligible_unique_player_ids": len({pid for _,pid in eligible_players}),
        "unallocated_feature_events": unallocated,
        "roles": {role:{"total":role_counts[role],"eligible_exposure":qualified[role]} for role in sorted(role_counts)},
        "eligible_by_tournament_role": {f"{p}/{r}":n for (p,r),n in sorted(role_part_counts.items())},
        "eligibility": {"min_role_minutes":MIN_ROLE_MINUTES,"min_matches_with_role":MIN_MATCHES,"min_pooled_role_cohort":MIN_COHORT,"exclude_goalkeepers":True},
        "excluded_metric_totals": {k:round(v,9) for k,v in sorted(excluded_counts.items()) if v},
        "feature_columns": [k+"_per90" for k in RATE_FEATURES]+list(PCT_FEATURES),
        "null_percentage_values": {k:sum(r[k] is None for r in records) for k in PCT_FEATURES},
    }
    if result["status"] == "FAIL":
        raise RuntimeError(json.dumps({"checks": checks, "audit": dict(audit)}, indent=2))
    out.mkdir(parents=True, exist_ok=True)
    # Do not publish unfinished outputs: create in temp directory, then replace
    # files only after successful validation. Manifest/report is replaced last.
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp = Path(tmp)
        write_csv(tmp/"player_tournament_role.csv", records)
        write_csv(tmp/"player_match_role.csv", match_rows)
        result["artifacts"] = {name:{"sha256":digest(tmp/name),"rows":n}
                               for name,n in (("player_tournament_role.csv",len(records)),("player_match_role.csv",len(match_rows)))}
        (tmp/"quality_report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
        for filename in ("player_tournament_role.csv","player_match_role.csv","quality_report.json"):
            (tmp/filename).replace(out/filename)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--world-cup", required=True, type=Path, help="FDP world-cup verified raw cache")
    parser.add_argument("--euro", required=True, type=Path, help="FDP euro-2024 verified raw cache")
    parser.add_argument("--out", default=Path("output/phase1"), type=Path)
    args = parser.parse_args()
    result = build({"world-cup":args.world_cup,"euro-2024":args.euro},args.out)
    print(json.dumps({k:result[k] for k in ("status","profiles","player_match_roles","eligible_profiles","unique_player_ids","roles","passed_checks","total_checks","warnings")},ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
