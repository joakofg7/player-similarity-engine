# Phase 5 — historical robustness and case review

## What is validated?

This phase tests computational correctness and sensitivity of the exact KNN retrieval on the two available tournaments. It does not evaluate whether a scout would identify the same tactical profile, forecast future performance, or make a successful recruitment decision. The three historical case dossiers are statistical illustrations and prepare a human video review; no video has been reviewed.

## Verified input and exposure

Load the Phase 1 and Phase 2 quality gates, verify artifact hashes, require matching lineage and exact eligible profile keys, and reconcile every eligible match-role row to the tournament-role totals (minutes, match count, underlying event counts and frozen style vector). Rates are recomputed as summed event counts times 5400 divided by summed exposure seconds. Proportions use summed counts and their original minimum denominator. Never average precomputed per-match rates, impute a missing share, mix roles or add outcome metrics to the representation.

## 1. Leave-one-match-out query sensitivity

For each of 305 eligible profiles, omit each of its 1,324 match-role records in turn, reconstruct all selected features and transform using the **same frozen pooled Phase 2 feature specification**. The baseline uses the full query and all eligible reference profiles. The stressed ranking uses the reduced query against the same fixed reference profiles; exclude every profile sharing the query player identity and deduplicate candidates before ranking, just as in Phase 3. Because this is a perturbation around a pooled reference, this is not an independent training/test split.

Two policies are reported:
- Main stress test: at least 180 reconstructed role minutes, two matches, and all selected shares defined at their original minimum denominator. The relaxed threshold exists only to measure sensitivity; it does not admit new original candidates.
- Strict subset: the reduced query still meets the original 270-minute, three-match exposure rule and the selected share denominators. Compare the same baseline reference. Exclude, count and report invalid omissions rather than replacing them.

Report top-five identity overlap (intersection size divided by five), whether the baseline top-one remains first, whether it remains anywhere in the new top five, and Spearman rank association between complete distinct-identity lists (canonical tie order). The per-neighbour support statistic is the fraction of valid query omissions in which that candidate identity appears in the top five. It is not a probability that the player is a good match. Aggregate by taking per-query means first, then summarising across query profiles; a player with two different role/tournament profiles contributes two queries. Also report the original exposure strata [270,360), [360,450), and >=450 minutes. The strata differ in composition, so the descriptive association with stability is not a causal effect of minutes.

## 2. Two-sided match stress

With a fixed seed, make 20 independent draws of one actual match omission per **profile**. A profile whose selected omission is invalid is absent for that trial, without redrawing. For each valid query, rank both the original and the perturbed profile against exactly the same retained candidate profile keys, and deduplicate identities separately before comparing. Both the query and candidate observations are perturbed. Report attempted/eligible/evaluated query trials and candidate identity retention relative to the original full cohort. A candidate's best historical profile can legitimately change. This is a joint sensitivity experiment, not a match-block bootstrap (a fixture can be present in several different profiles) or a confidence interval. Results are conditional on surviving reduced exposure.

## 3. Feature group sensitivity

Hold all normalized vectors fixed. For every role and retained action block, multiply that entire block by 0.5 or 1.5, or set it to zero (ablation), then renormalize all remaining weights to sum to one. Recompute the complete same-role distinct-player ranking. No feature-selection or scaling refit. Report sensitivity overall, by role and by action block; a zero multiplier removes information more drastically than plausible weight changes. Score calibration is not reused for these hypothetical distances. The original weights and KNN are unchanged.

## 4. Cross-tournament identity retrieval

As a separate diagnostic, for each role and direction (World Cup -> Euro and Euro -> World Cup), fit the existing Phase 2 feature selection, redundancy screening, robust scalers and block weights **using only eligible reference-tournament profiles**, with at least ten training profiles and three independent blocks. The role universe and original exposure eligibility were set in previous phases; all numeric fitting and feature selection in this experiment uses the training partition only. Do not select or refit based on target values. Transform the target-tournament profiles using the training specification, exclude those missing selected features, and count missing target profiles.

Identify source-tournament queries whose same identity has an eligible target-tournament profile in the same role. Search the target partition, temporarily **allow the same provider identity solely for this diagnostic**, and deduplicate target identities. Record retrieval rank, midrank for exact distance ties, top-one/top-five and the per-query uniform-identity random baseline (1/N and min(5,N)/N). These statistics measure how often a player's observed role-style remains distinctive across these two tournaments under a train-only transform, not how accurately the engine finds a tactical analogue of another player. Opposite directions often involve the same identities and are not independent; report both the number of paired directional queries and the number of distinct identities. Different-role observations are not compared. No external test or inferential claims are made.

## Actual results

- 305 queries / 272 distinct identities, 1,324 eligible match-role records, 1,305 valid relaxed omissions. 831 omissions retained the stricter exposure requirement (192 queries).
- Mean query-only top-five overlap **69.1%**; strict subset **76.8%**. The baseline first candidate remains first on average **50.1%** of valid omissions, conditional on query.
- 6,100 attempted two-sided query trials, 5,973 evaluated; mean per-query overlap **54.9%**. Mean retention of eligible candidate identities across evaluated trials was **98.2%**.
- 2,714 group weight perturbations; mean overlap **89.3%**. 1,357 block ablations; **66.4%** overlap.
- 32 identities appear in both tournaments; 29 have at least one same-role pair. All 58 paired directional queries were evaluated; top-five same-identity retrieval 19/58 (32.8%) versus 16.6% average uniform baseline. Top-one retrieval 6/58 (10.3%) versus 3.3% average uniform baseline. These are small, correlated, historical samples.
- Descriptively, query-only top-five overlap rises from 63.2% for 270–<360 reconstructed role minutes to 79.4% for >=450 minutes; role/team composition is uncontrolled.

The ranking is not uniformly stable. The result supports showing a shortlist and sensitivity information, not presenting the first neighbour as definitive. Low separation from Phase 4 is consistent with the exploratory nature of the model, not an external validation.

## Outputs and reproduction

```bash
python -m pse.validation --phase1 output/phase1 --phase2 output/phase2 --out output/phase5
python -m pse.case_review --phase2 output/phase2 --phase5 output/phase5 --case PLAYER_ID:TOURNAMENT:ROLE
PSE_PHASE1=output/phase1 PSE_PHASE2=output/phase2 python -m unittest discover -s tests -p test_validation.py -v
```

Phase 5 uses the standard library only. Repeat `--case` for several historical examples. Private files remain under the ignored output directory: `profile_stability.csv`, `neighbor_omission_support.csv`, `match_omission_trials.csv`, `cross_tournament_identity_trials.csv`, and the optional `case_review.md`. The latter contains exact profile metadata, ranked candidates, feature-level differences and an analyst worksheet; review multiple games and contrasting phases of play without initially seeing the similarity score to mitigate confirmation bias. The public snapshot is the aggregate audit and tests, without individual player rows or case results.

Source: StatsBomb Open Data, pinned revision in the source module. For a public interface, review source terms, attribution and permitted display. Do not expose private player exports by embedding them into a public webpage without review.
