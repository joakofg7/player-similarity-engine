# Phase 7 — European League Edition 2017/18 / Edición ligas europeas

## Source and public use

The [dataset release](https://doi.org/10.6084/m9.figshare.c.4415000.v5) contains event-level Wyscout observations. The first author's [documentation](https://github.com/jonpappalord/soccer_logs_exploration#data-records) states that its datasets are CC BY 4.0. See the [2019 peer-reviewed paper](https://doi.org/10.1038/s41597-019-0247-7), [licence and attribution](league-data/NOTICE.md), and [pinned archive/quality audit](../snapshot/phase7/league_audit.json). The published data comprise derived season profiles, not raw events. All changes to the source are documented. Do not mix these vectors with the private StatsBomb vectors: their metrics and position definitions differ.

| League | 2017/18 matches | Source events |
|---|---:|---:|
| Premier League | 380 | 643,150 |
| La Liga | 380 | 628,659 |
| Serie A | 380 | 647,372 |
| Bundesliga | 306 | 519,407 |
| Ligue 1 | 380 | 632,807 |
| Total | 1,826 | 3,071,395 |

The five complete league fixture inventories are checked for the exact double round-robin. Nine of 3,652 team-match records are excluded (six missing substitution lists; three invalid chains); event totals reconcile transparently to accepted outfield regulation events and exclusion groups in the audit. Thus coverage of fixtures is complete, but some team observations are omitted rather than invented. The files are verified against Figshare file IDs, published size/MD5 and recorded SHA-256; only the 2017/18 club league files are modelled.

## Exposure and eligibility

- Match starting eleven, bench, substitutions and recorded dismissal minutes determine nominal minutes. Stop at 90 minutes. Discard events after the 45-minute regulation boundary of each half; exclude unassigned events, goalkeepers and events without attributable positive exposure. A one-minute tolerance addresses source substitution-minute rounding; out-of-interval events are counted and excluded.
- Primary role comes from the source player catalogue: DEF, MID, FWD. It is not a match-level tactical role or a classification of positions from tracking. This edition does not distinguish centre-backs, full-backs, wingers etc. The earlier StatsBomb edition remains separate.
- A profile is a player + historical club + league + role combination, not the current club in the player's metadata. Minimum 900 nominal minutes and 10 observed matches. Seven additional eligible club profiles belong to players with more than one profile; same-identity candidates are deduplicated.
- 1,499 eligible profiles / 1,492 distinct identities: 602 defenders, 583 midfielders, 314 forwards. These are historical 2017/18 samples, not current scouting recommendations.

## Feature definitions

Use attempted event volume/90, not outcome ranking. Coordinates are percentage of the nominal pitch, oriented towards the attacking team's goal. No source tracking or xG is available. Event-geometry thresholds are explicit analyst-defined approximations.

- Open-play pass: event 8. Long pass: Euclidean distance ≥30m on a nominal 105×68m pitch; long-pass share uses passes with valid geometry. Progressive pass: endpoint x minus origin x ≥10 percentage points. Final-third entry: origin x below 2/3 and endpoint x at/above it. Penalty-area entry: origin outside and endpoint within x≥84, 20≤y≤80. Cross: subtype 80. Key pass/assist: event 8 tagged 301 or 302 (count once).
- Ground defending duel: event 1 subtype 12; aerial duel: event 1 subtype 10; interception: tag 1401; clearance: subtype 71 or tag 1501 once; tagged take-on: event 1 subtype 11 with tag 503/504. Non-penalty open-play shot: event 10 (set-piece shots and penalties are separate events excluded from this feature).
- Involvement positions: event types 1, 7, 8, 10 with observed origin. Mean longitudinal event position = mean x /100; wide involvement share = y≤20 or ≥80. These are **event locations**, not off-ball position or tracking measures.
- Shares require at least 20 eligible observations. Incomplete or low-variance candidates are dropped across the cohort, not zero-imputed. Raw counts are combined before forming rates. Log1p for rates, identity transform for shares, winsorisation at P5/P95, median/IQR scaling. Greedy predeclared role-specific blocks: first one feature per block, then up to two, skip absolute Spearman rho ≥0.85, at most eight dimensions. Equal total weight per retained block. Different league strengths/contexts are not adjusted.

## Retrieval, projection and robustness

Exact weighted Euclidean distance, all selected dimensions. Role reference fits and empirical closeness distribution are frozen. Filtering by league, minutes and name/club occurs before ranking and player-ID deduplication. Query identity excluded everywhere. Score = proportion of different-identity reference pairs farther away, with midrank ties. Not a probability, quality score or transfer recommendation. PCA is a two-dimensional, weighted SVD projection; exact ranking is independent of it. Neighbour recall of the PCA map is reported because the two axes lose information. Clustering was not evaluated in this edition.

Every eligible profile receives all valid single-match omissions, keeping the original scaler and candidate population. Omission support is unfiltered top-five identity presence. The omitted profile need not still satisfy the initial 900-minute gate (it is a perturbation, not a new season cohort); denominator and geometry checks remain in force. Joint sensitivity independently omits one valid match per profile for 12 deterministic trials; ±50% block weighting uses renormalised weights. Reported overlaps are proportions of the original top-five distinct identities recovered. No human/video or current data validation is claimed. Phase 8 adds an independent temporal replication design and rank-blind video review workflow: [casebook methodology](casebook_methodology.md).

## Reproduce

```bash
pip install -r requirements-phase4.txt
python -m pse.league --download
python -m pse.league_dashboard
python -m unittest discover -s tests -p test_league.py -v
```

With a pre-downloaded validated cache, omit `--download`. The raw input and intermediate output stay within ignored directories. The derived profiles are written to versioned, SHA-256-pinned script chunks in `docs/league-data`. Pages uses the `main` branch /docs. The former synthetic demo remains at `docs/demo.html`; private StatsBomb exports are not included. The browser-script test checks all 1,499 query populations, UI interactions and 29,980 ranked candidate outputs against an independent Python oracle (DOM/canvas stub, not layout testing).
