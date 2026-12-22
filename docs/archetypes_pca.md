# Phase 4 — dimensionality reduction and exploratory archetypes

## Inputs and geometry

Use only the six eligible Phase 2 role cohorts, loaded using the Phase 3 verification gate. A role's input matrix is its frozen robust-normalised style vectors z multiplied coordinate-wise by sqrt(feature weight). Euclidean distance in this weighted matrix equals the original KNN distance. Do not mix roles, re-standardise the weighted features, add performance outcomes or fit on the reduced map. The model unit remains the player–tournament–selection–role profile. An identity can have multiple observations; each profile contributes once to the fit.

## PCA map and diagnostics

Fit PCA by singular value decomposition after mean-centering the weighted matrix. Orient each axis by making its largest absolute coordinate loading nonnegative; explained variance is the squared singular value divided by the sum of all squared singular values. Signs and nearly-degenerate axes are not universal tactical directions. The visual map uses the first two components, with equal physical scales on both axes. Coordinates and role axes stay fixed for filters; zoom and filtering do not refit PCA.

For each role report:
- Variance retained by each component and the first two together.
- Spearman rank association between all different-player pair distances in the original weighted space and in 2D; relative distance stress, computed as the root of squared distance error divided by original squared distances.
- Mean top-five distinct-player neighbour identity recall in 2D against the exact full-dimensional neighbours, applying query identity exclusion and best-profile-per-identity on both sides.
- Median and 10th percentile of two-dimensional subspace overlap against 30 fits using identity-grouped 80% subsamples: mean squared cosine of principal angles. This checks subspace, not exact displayed axis orientation.

The map is exploratory and does not replace full-dimensional KNN. The smaller CM cohort's higher retained variance also reflects fewer selected features and is not evidence that the cohort is more representative.

## K-means and conservative acceptance policy

Test k = 2, 3, 4, 5 for roles with at least 25 different provider player IDs. Fit Lloyd K-means to the **full weighted feature space**, with 20 deterministic initialisations and a fixed seed schedule. Canonical cluster numbering sorts centroid coordinates; it is not ordered quality. Diagnose profile counts and unique IDs per group, silhouette, inertia and stability.

Resample 80% of distinct identities (floor) without replacement, keeping every profile of any selected identity together. Fit 30 models per candidate; count a fit as valid only if all groups exist with at least three different training identities per group. Compare predicted labels for all full-reference profiles with full-fit labels using adjusted Rand index (ARI). This internal stability statistic is label-invariant but not an external validation. Additionally align labels against the base fit using the training portion only (maximum overlap assignment) to measure agreement on held-out profiles. A held-out profile is excluded from that subsample fit but is included in the base fit; this agreement is a sensitivity measure, not out-of-sample predictive accuracy. Missing agreement is null. The 30 subsamples overlap, so their distribution does not define independent confidence intervals.

Pre-set heuristic acceptance gates (not universal thresholds):
- At least five different player IDs per full-fit group, with at least max(5, ceil(10% of cohort profile count)) profiles.
- Silhouette at least 0.25.
- Median subsample ARI at least 0.65; 10th percentile at least 0.40.
- At least 80% of the 30 subsample fits valid.

Among passing candidates select the highest unrounded silhouette, then median ARI, then smaller k. No passing candidate means no accepted group assignment, not a fallback to arbitrary labels. CM is not attempted. The numeric thresholds were chosen as cautious exploration heuristics before running the real data, not tuned to manufacture a successful result. With wider samples they should be reviewed prospectively.

If a candidate passes, report centroid differences against the role average (the three largest absolute normalized differences, with direction), cluster sizes and profile assignment margin (second nearest centroid distance minus nearest), plus aligned held-out agreement. These descriptions are statistical markers, not asserted tactical identities, talent or player quality. In the actual two-tournament build none passed the policy. There are deliberately no cluster labels assigned to individual profiles. This is evidence against sufficiently separated and stable groupings under the tested policy, not proof that football archetypes do not exist.

## Reproduce

```bash
python -m pip install -r requirements-phase4.txt
python -m pse.archetypes --phase2 output/phase2 --out output/phase4
python -m pse.pca_view --phase4 output/phase4 --out output/phase4/pca_explorer.html
PSE_PHASE2=output/phase2 python -m unittest discover -s tests -p test_archetypes.py -v
node tests/test_pca_preview.js output/phase4/pca_explorer.html
```

Open the generated HTML locally. It includes private player profiles and is not suitable for public distribution without review of data rights and attribution. It has ES/EN controls, fixed role axes, tournament/name filtering, clickable points and an accessible profile table. The Node smoke test exercises logic with a DOM/canvas stub, not browser rendering. Previous phases do not require these optional dependencies. Exact hashes and reproducibility are validated using the pinned package versions on a single environment; numeric output may vary slightly across platforms or BLAS libraries.

Outputs:
- `role_models.json`: private weighted PCA center, components, weights and accepted cluster centers (null if none).
- `profile_projection.csv`: private profile coordinates and any accepted group assignments, margin and stability.
- `pca_explorer.html`: private offline visualization.
- `archetype_audit.json`: aggregate evidence, including phase 2 lineage and private model/projection SHA-256. This audit alone can be published.

## Limitations and next work

International tournament profiles are short snapshots, influenced by team tactics, opponents, game state, role and availability. Identity resampling is not match-level or time-separated robustness. Clustering geometry depends on the chosen metrics and K-means' spherical-partition bias; weak silhouette does not prove a lack of alternative structures. PCA focuses on variance, not tactical relevance. No age/current club/market context is present. The next step is match-level exposure and stability, cross-tournament comparisons where valid and qualitative/video evidence. The public interface must show the projection limitations and only approved data with provider attribution.

Data source: StatsBomb Open Data, pinned revision in the source module.
