# Phase 2 — role-specific style feature preparation

## Objective and status

Executed against the exact Phase 1 analytical exports regenerated from the pinned StatsBomb Open Data revision. Both regenerated CSV SHA-256 digests match the published Phase 1 snapshot. The result is a **frozen reference representation**, not yet a retrieval model, clustering solution or validated talent score. No player names, feature rows or player identifiers are published in the repository.

## Input and eligibility

Read `output/phase1/quality_report.json`, reject a failed gate, mismatched source revision, mismatched grain or hash, duplicate profile key, invalid rates or eligibility flags. Verify both Phase 1 export hashes. Select all 305 eligible profiles (272 unique player IDs) using the existing 270 minute / three-match / minimum ten profile thresholds. Identity is tournament, team, player ID and role. A person can appear in both competitions. Each profile is equally weighted when fitting its role cohort; there is no player deduplication at fit time or competition strength adjustment. GK and AM are excluded exactly as in Phase 1. No age or transfer data is inferred.

## Separate observed style and performance context

The style candidate groups in `pse/style.py` are declared in advance by football role, not tuned to a player's reputation or desired neighbour. There are 84 role-feature combinations, including per-90 observed action frequencies and three possible behaviour shares:

| Derived share | Definition | Minimum exposure of denominator |
|---|---|---:|
| long_pass_share | Long open pass attempts / open pass attempts | 20 |
| cross_share | Cross attempts / open pass attempts | 20 |
| progressive_carry_share | Progressive carries / carries | 10 |

Each uses the aggregate event counts, not a mean over matches. A share is a fraction in [0,1]; a denominator below the threshold is missing, never zero. All other candidates derive from the Phase 1 rate definitions. Explicit outcome and efficiency context is stored separately: non-penalty xG and goals per 90, passing and dribbling completion, dispossessions and miscontrols per 90. Context nulls are retained (217 missing dribble completion rates). These fields cannot enter style selection or the future distance automatically. Some observed activities involve execution (e.g. completed progressive passes and shot assists), so "style" here means observed action profile, not a causal isolation of preferences or quality.

## Feature selection

1. Fit each pooled historical role separately, with the six declared sets of candidate groups. Never mix positions.
2. Reject a feature with any missing observation in its eligible cohort, fewer than four distinct values, more than 80% tied at one value or a zero transformed IQR. There is no mean/median imputation. With this fixed real sample all 84 candidates passed initial coverage/variation screens.
3. Calculate pairwise Spearman correlations on complete raw candidate columns with average ranks for ties. Reject a proposed addition if absolute rho is at least 0.85 against any already-selected feature; audit its strongest blocking feature and rho.
4. Greedy selection: first choose one feature per block in declared priority order, then up to a second per block. Cap total dimensions at `min(8,max(4,n//4))` as an explicit small-sample heuristic, not a cross-validated optimal dimension. A role must retain at least three blocks; otherwise fail and review.
5. The 42 retained role-feature combinations correspond to 16 different feature definitions (not 42 distinct metrics). Nine candidates were redundant at the threshold; 33 were not retained because of role priority or dimension/block cap. No profile was lost. Maximum absolute raw selected correlation: 0.833 (rounded).

## Frozen robust scaling

For each selected feature and role:

- Transform nonnegative per-90 counts with log(1+x); shares stay on their original fractional scale.
- Fit empirical 5th/95th percentiles on the transformed reference cohort (linear interpolation/type 7). Clip feature values at those bounds, not player records. A total of 263 selected feature observations are clipped in the snapshot; counts are audited separately for low/high tails. These bounds are a modelling choice, not proof of data error or extreme performance.
- Subtract the median of clipped reference values and divide by their interquartile range. The reference median is zero, IQR one (within numerical tolerance). No fitted statistics change when filtering the reference data or transforming a new eligible same-role profile.
- Give every retained action block equal total weight; split this weight equally among its features. Persist all transforms, scales, ordered feature names and positive weights summing to one. The future distance contract is weighted Euclidean on same-role normalized vectors. Distances are not currently computed; no similarities or player rankings are published here.
- Use the original private reference specification for any filtering/transform. Do not silently impute missing selected features or recalculate scalers from the filtered subset. Cross-role distance is invalid.

The report records raw candidate distribution, coverage, ties, pairwise correlations, rejection reasons, selected dimensions, clipped values, normalized median/IQR/range and normalized Spearman redundancy. It also reports the two partition median shifts (only where each contains at least five eligible records). These are descriptive diagnostics and not significance tests or league-strength corrections; central midfield has six Euro profiles and ten World Cup profiles and is especially unstable.

## Validated outcomes

| Role | Eligible profiles | Dimensions | Action blocks | Max raw absolute rho |
|---|---:|---:|---:|---:|
| CB | 106 | 8 | 4 | 0.833 |
| FB | 75 | 8 | 5 | 0.803 |
| DM | 46 | 7 | 4 | 0.721 |
| CM | 16 | 4 | 4 | 0.779 |
| W | 32 | 8 | 5 | 0.734 |
| ST | 30 | 7 | 5 | 0.549 |

All 23 Phase 2 quality gates passed; 28 total unit and opt-in acceptance tests passed, including repeated deterministic builds of both phases, tamper rejection, missing-value handling, correlation, clipping, outcome-feature independence and filter invariance. The original published Phase 1 artifact hashes also reconciled after downloading the source caches again.

## Reproduce

From the repository root, after Phase 1 has passed:

```bash
python -m pse.prepare --phase1 output/phase1 --out output/phase2
python -m unittest discover -s tests -v
PSE_PHASE1=output/phase1 python -m unittest discover -s tests -v
```

To run all acceptance tests against the actual event cache, also set `PSE_WORLD_CUP` and `PSE_EURO` as described in README. PowerShell: set `$env:PSE_PHASE1 = "output/phase1"`. No extra dependencies. The source data is the immutable StatsBomb snapshot described in Phase 1.

Private outputs (ignored by Git):

- `style_spec.json`: fixed role fitting metadata, ordered feature and block definitions, transforms, clipping bounds, centers, scales and weights.
- `style_vectors.json`: one record per eligible profile with aligned raw and normalized vectors; spec SHA-256 binds vector ordering to the fitting metadata.
- `performance_context.csv`: same profile key with independent contextual metrics and coverage denominators. Missing values remain blank.
- `quality_report.json`: aggregate diagnostic report, upstream hashes and output artifact hashes, written last. Validate exact hash relationships before use.

Phase 2 public snapshot contains only aggregate statistics, code and tests. Do not publish player-level feature or vector exports. The next phase will implement and inspect nearest-neighbour retrieval, including exclusion of all profiles for the query identity, role-consistent weighted distance, feature contributions and sensitivity to feature or cohort changes.

## Limits

The data aggregate two short historical international tournaments, captures event activity rather than tracking or video, depends on team context and match situations, and contains unequal sample sizes and recurrent player identities. The robust scaling and role grouping are transparent testable design choices, not validated football truths. A performance metric that is absent from the distance can still be statistically associated with action volume; separation does not eliminate all confounding. External football validation and stability of retrieval remain future work.
