# Phase 6 — Player Similarity Engine dashboard

## Editions and deployment

- Public: `docs/demo.html` is self-contained browser code and independently simulated match/role observations (18 profiles per role, six roles, 108 total). No actual StatsBomb player-level observations, vectors, projections or names are in it. The simulation includes repeat identities.
- Private: `output/phase6/Player_Similarity_Engine_Private.html` incorporates the validated local historical features, frozen scalers, PCA, Phase 5 stability, and recomputed per-candidate omission support. It is an offline HTML file: no server or API needed. Do not share or commit it.
- Rebuild using `python -m pse.dashboard --mode demo` or `--mode private` after installing the pinned Phase 4 requirements; private generation requires validated Phases 1, 2, 4 and 5. CLI arguments allow alternate input directories. The synthetic demo is preserved at /demo.html; the European League Edition now occupies /index.html. Deploy Pages from main /docs.
- ES and EN, with `?lang=en` for direct entry; locale toggle inside the app. Download CSV contains the currently displayed ranking.

## Interpretation

Choose a query within one role, then filter candidates by edition, minutes or name/team. Filtering never refits the role cohort or the score calibration. Search uses exact weighted Euclidean distance on frozen normalised style variables; the query identity is excluded entirely and each candidate identity contributes only its best eligible profile. Closeness is an empirical reference-distance percentile, not a probability, quality rating or transfer recommendation.

Pair comparison displays raw values and distance contributions; the radar shows empirical feature percentiles, not a measure of quality. PCA uses fixed weighted role axes; projection proximity is approximate, not the retrieval distance. No clusters were accepted in the historical validation; public demo does not evaluate clusters.

Stability is descriptive: leave-one-match-out top-five overlap, bilateral perturbation overlap, block-weight sensitivity and candidate-specific omission support are computed against the unchanged role reference. They do not prove a candidate is suitable. The historical match sample is short and context-dependent; qualitative video validation remains pending.

## Verification

The Node.js smoke test runs the actual embedded script with a DOM/canvas stub and exercises rankings, identity exclusion, score bounds and monotonicity, filtering, reset, comparison, PCA, English and empty results. It is not a real browser layout test. Optional tests compare every private query's top 20 to the audited Python engine:

```bash
PSE_PHASE2=output/phase2 PSE_PRIVATE_DASHBOARD=output/phase6/Player_Similarity_Engine_Private.html python -m unittest discover -s tests -p test_dashboard.py -v
```

The public dashboard's synthetic observations are generated using a fixed seed and original role-specific feature definitions; its distances, PCA, leave-one-match-out support and perturbation evidence are calculated rather than hardcoded.
