# Phase 3 — exact nearest-neighbour retrieval

## Scope and reproducibility

Phase 3 consumes the validated local Phase 2 outputs. It checks revision, quality gate, SHA-256, byte sizes, specification/vector binding, role features and block weights, vector dimensions, recomputed scaling, eligible population and performance-context keys. This is error detection and internal consistency, not a cryptographic signature against an adversary who can replace all artifacts. The index is an exact in-memory scan with no external Python dependencies; at 305 profiles approximate search is unnecessary.

## Distance and interpretation

Given same-role normalized vectors q and p and frozen Phase 2 feature weights w, squared distance is the sum of w[j] * (q[j] - p[j])²; distance is its square root. Lower values mean closer observed style under these definitions. Each retained action block has equal total weight; execution-related outcome metrics are displayed separately, not used as distance inputs. Selected style action rates may still reflect execution. Profile keys are tournament, selection ID, player ID and role, not just names.

The displayed closeness percentile is calculated against every unordered pair of eligible profiles in the same role whose player IDs differ. If N is the number of such pairs, the score is 100 × (number of reference distances greater than d + half the number equal to d) / N. Exact ties receive midranks, so identical vectors need not obtain 100 and the smallest empirical nonzero distance need not obtain 100. It is an empirical reference-rank, not a calibrated probability, accuracy, percentage of shared attributes or talent assessment. Pair distributions give repeated tournament profiles their own observations; percentiles from different roles should not be used for cross-role comparisons. Candidate filters do not refit the feature scales, weights or reference pair distribution.

All other profiles sharing the query player ID are excluded. Candidates must share the same model role, satisfy selected tournaments, selections and reconstructed minutes, then are ordered by unrounded squared distance and canonical profile key. The default retains only the best eligible profile per distinct candidate player ID. The all-profiles option retains each eligible historical candidate profile; it never includes any profile of the query ID. Candidate minutes cannot restore profiles excluded during Phase 1/2. The ranking may be empty; requesting more neighbours than exist returns the available candidates. No age/current club/price filters are available because the source does not supply these attributes for this analysis.

## Explainability

Each result exposes feature and group squared contributions, their percentage shares of total squared distance, raw rates/ratios, normalized values, candidate-minus-query deviation and clipping flags. Contributions sum to squared distance (not distance itself). The largest gaps are ranked by weighted squared contribution, excluding zero contributions; the closest features are ranked by absolute normalized differences. At zero distance difference shares are undefined and represented by null. Clipping can make distinct raw tails coincide, so raw values and flags are essential for interpretation. Performance evidence is separate, retains missingness and never affects ranking.

## Local commands

From the repository root, after reconstructing the earlier phases:

```bash
python -m pse.similarity --phase2 output/phase2 find --role DM --tournament euro-2024
# Replace PLAYER_ID with an ID returned by find.
python -m pse.similarity --phase2 output/phase2 neighbors --player-id PLAYER_ID --role DM --tournament euro-2024 --k 5
# Restrict candidates without changing the query profile:
python -m pse.similarity --phase2 output/phase2 neighbors --player-id PLAYER_ID --role DM --tournament euro-2024 --candidate-tournament world-cup --min-minutes 350 --json output/phase3/query.json --csv output/phase3/query.csv
python -m pse.retrieval_audit --phase2 output/phase2 --out output/phase3
```

Name search ignores accents and case. Specify the role, tournament and selection ID when an ID matches multiple profiles. Repeat candidate tournament or candidate team ID options to include multiple choices. JSON provides detailed explanations; CSV provides a flat private analyst export. Player-level outputs are not distributed or committed.

## Evidence and limits

The aggregate audit exercises every eligible query, all directed same-role different-player candidate pairs, full ranking, de-duplication, filters, score calculation, contribution reconciliation and top-k truncation. It includes a comparison against an independent distance enumeration. This is computational correctness, not a test of sporting validity, future performance or suitability to recruit. The cohort has only 16 central midfield profiles and consists of two short international tournaments. Differences in team tactics, opponents, game state, tournament and role may dominate profile distance. Clustering, PCA, match-level sensitivity and qualitative/video validation are next steps.

Source: StatsBomb Open Data, pinned revision in the source module. Public repository contains code and aggregate audit evidence only.
