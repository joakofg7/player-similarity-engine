# Phase 1 — methodology and feature contract

## Data and grain

StatsBomb Open Data, repository `hudl/open-data`, fixed revision `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`. Competition/season IDs 43/106 (World Cup 2022), 55/282 (Euro 2024). Source is the companion Football Data Platform verified cache: competitions inventory, match list, events and lineups for each fixture. Download from the original provider using the companion repo; no private club data.

The first CSV uses tournament, match_id, team_id, player_id, role as the key. Aggregation across matches uses tournament, team_id, player_id, role. Use provider ID, never display name, for identity. One player may have multiple records. The future nearest-neighbour model must exclude **all** other profiles of the query player by default to avoid self-matches.

## Time / role exposure

Each period is timed from its relative clock to the final Half End event; the maximum recorded end timestamp in each period is used, including added time. Period 2 starts after the actual length of period 1; periods 3/4 follow the actual previous periods. Half-time breaks and shoot-outs are not counted. This is recorded exposure, neither official rounded minutes nor physical tracking of time on pitch.

Events are sorted by period, timestamp, and event index. Starting XI creates exactly 11 registered players. Substitution replaces the outgoing registered player with the replacement at the recorded time, inheriting the outgoing slot's position until the next tactical change. A temporary off closes an interval but retains the registered slot; return reopens it. Direct red or second yellow removes the registered slot; a bench dismissal does not. Tactical Shift modifies only the positions of currently registered players and never changes membership. State transitions of zero duration generate no exposure. An occupancy sweep checks that no team has more than 11 simultaneous active players. Player-match-role exposure is total seconds across non-overlapping intervals. Event attribution uses active interval; within 1 second of a boundary an exact event-position match may resolve the assignment. Unattributed candidates are excluded and counted; matched data coverage must exceed 99%.

For independent audit, convert source lineup segments using their explicit period and nominal offsets 0/45/90/105 minutes. Recorded intervals sometimes contain negative or overlapping times: 76 player-roster entries in this snapshot. No exposure is sourced from these segments. Report valid-lineup versus reconstruction differences >3 seconds, plus mismatches in tactical diagrams, rather than silently updating player membership from them. Reconstruction can still differ from an official minutes statistic.

| Role | StatsBomb position IDs |
|---|---|
| GK | 1 |
| CB | 3, 4, 5 |
| FB (full-back/wing-back) | 2, 6, 7, 8 |
| DM | 9, 10, 11 |
| CM | 13, 14, 15 |
| AM | 18, 19, 20 |
| W (wide midfield/wing) | 12, 16, 17, 21 |
| ST | 22, 23, 24, 25 |

The grouping is an explicit modelling choice rather than a provider's learned set of roles. Do not mix GK and outfield profiles. Separate role cohorts rather than average a player's different positions.

## Metrics, units and features

Feature-event candidates: Pass, Carry, Dribble, Shot, Pressure, Duel, Interception, Block, Clearance, Ball Recovery, Dispossessed, Miscontrol. Candidate action count includes all such attributed events, including penalty shots and non-tackle duels, even when they do not contribute to any specific feature. Other provider event types are not feature actions. Periods 1–4 only. Aggregate totals first; never average per-match rates. Rate = numerator × 5,400 / exposure seconds. Shot xG is provider-supplied, not a trained xG model.

| Field / base count | Definition |
|---|---|
| passes / completed_passes | Pass events; complete if provider outcome absent |
| open_passes / open_completed_passes | Same, but omit restart deliveries (Corner, Free Kick, Goal Kick, Kick Off, Throw-in). Subsequent play is retained. |
| progressive_passes | Completed open passes reducing Euclidean distance to goal centre (120,40) by >=10 **source pitch units**. Custom threshold; not StatsBomb's official progression metric. |
| final_third_passes | Completed open pass start x <80, end x >=80 |
| box_entry_passes | Completed open pass starts outside and ends inside x >=102, 18 <= y <=62 |
| long_passes | Open pass attempts with provider length >=30 units |
| crosses | Open pass attempts flagged cross |
| shot_assists | Pass flagged as shot_assist or goal_assist, including set pieces; count once |
| carries | Carry events |
| progressive_carries | Carry reducing distance to goal centre by >=10 source units |
| final_third_carries / box_entry_carries | Analogous entry definitions for carries |
| dribbles / completed_dribbles | Dribble events / outcome Complete |
| nonpenalty_shots, nonpenalty_xg, nonpenalty_goals | Shot events excluding type Penalty; sum provider xG, shot goals only (own goals excluded) |
| pressures | Pressure events; not number of physical press actions tracked off-ball |
| tackles | Duel events with type Tackle (attempts regardless of outcome) |
| interceptions, blocks, clearances | Corresponding event types, regardless of outcome |
| recoveries | Ball Recovery events without recovery_failure flag |
| dispossessed, miscontrols | Corresponding event types |

Coordinate-based definitions use the provider's 120×80 coordinate system and orientation, not metres. Missing/malformed/out-of-pitch endpoints do not contribute to entry/progression counts and are audited. The parent event count remains. Percentages use summed numerator/denominator, not an average of game percentages:

- pass_completion_pct / open_pass_completion_pct: minimum 20 attempted passes for the relevant denominator.
- dribble_completion_pct: minimum 5 attempts.
- Below threshold: null (blank CSV). Null is not zero. Count of null values is reported by feature.

The dataset provides 24 per-90 count/value candidates plus 3 percentage candidates = 27. This list is **not** a final similarity feature vector. Some variables are correlated (e.g. pass volume and open pass volume); and goals, precision, xG measure aspects of performance rather than pure style. Phase 2 must separate these concepts and choose role-relevant variables deliberately, inspect coverage and correlation, and fix scalers on reference cohorts before applying user filters. A ranking distance must not be interpreted as probability or model accuracy.

## Quality gates and reproducibility

File hashes, expected file inventory, match/team consistency, event IDs and event-index uniqueness are checked. Candidate events and sums reconcile with reconstructed intervals, source shot/pass/non-penalty aggregates and both mart grains. The baseline 2,769 shots, 276 shot goals, 276.71 xG (provider xG sum rounded), 83.1% completion is independently checked against the prior Football Data Platform snapshot. The audit includes excluded counts, minimum exposure, finite rates, zero occupancy violation and warnings. Any failing gate aborts before output promotion. Exports are generated in a temporary directory, replaced only on successful validation and the quality report published last; check its content hashes on load, especially if a process was interrupted between replacements. The opt-in integration test compares two actual rebuilds byte for byte.

## Limits

The sample is deliberately historical and limited to two short national tournaments; only 1,021 distinct provider IDs with exposure, with variable match and role sample sizes. Pooling World Cup 2022 and Euro 2024 is an exploratory baseline, not a strength-of-competition correction. Small cohorts (especially CM, AM) are unstable. Do not use for current club identity, age, contract, transfer valuation or club-level rankings. No physical or tracking data, video context, tactical instructions, possession adjustment or inferred age. Role eligibility is a chosen exposure rule, not a learned talent threshold. All player-level output stays private pending source-terms review; use provider attribution and logo on future public analysis.
