# Player Similarity Engine

**Lab 09 · Football Intelligence — Phase 11: independent club-to-international transfer test.**  
Independent educational portfolio project by Joaquín Ferraro Gutiérrez.

[Español](README_ES.md) · [Feature definitions and methodology](docs/methodology.md) · [Real-data quality evidence](snapshot/quality_report.json) · [Test log](snapshot/test_results.txt)

The objective is to retrieve comparable footballers by their observed playing profile, not to predict quality, identify guaranteed transfers or rank players across positions. This release adds historical robustness tests to the explainable KNN engine, weighted PCA and guarded cluster analysis. **Phase 7 publishes 1,499 real historical league-club profiles under the Wyscout dataset’s CC BY 4.0 terms. The earlier synthetic demo remains available, and individual StatsBomb profiles remain private. Qualitative/video validation remains pending.**

![StatsBomb source attribution](assets/statsbomb-logo-compact.png)

## Phase 11 — Independent validation

[Open validation explorer](https://joakofg7.github.io/player-similarity-engine/transfer.html?lang=en) · [Methodology](docs/transfer_methodology.md) · [Audit](snapshot/phase11/transfer_audit.json) · [Tests](snapshot/phase11/test_results.txt)

No refit: the frozen Phase 10 feature/weight/scale/ridge specification is transferred to disjoint Wyscout World Cup 2018 and Euro 2016 matches, with league and nominal home inputs neutralized at training means for the contextual variant in both domains. Primary World Cup: 109 common identities; original versus neutral-context top-five neighbour persistence 27.71% vs 24.95%, identity top-five retrieval 48.62% vs 38.53%. Euro 2016 retrospective contrast: 80; 31.75% vs 29.00% and 51.25% vs 42.50%. Original remains primary. Neither tournament is a second club season or video/scouting validation.

## Phase 10 — Context-adjusted similarity

[Open experiment](https://joakofg7.github.io/player-similarity-engine/context.html?lang=en) · [Methodology and findings](docs/context_methodology.md) · [Audit](snapshot/phase10/context_audit.json) · [Tests](snapshot/phase10/test_results.txt)

Same-cohort comparison of the baseline and a role-specific ridge residualization against teammate/opponent event context plus league indicators. Fit on 1,412 opening-window profiles; evaluate 1,119 common profiles with the frozen model. Mean top-five identity overlap decreases from 7.22% to 5.37% (DEF), 10.41% to 8.05% (MID), and 16.00% to 11.29% (FWD). Retain baseline as the primary model; context adjustment is an experimental sensitivity analysis, not a validated improvement. Video review remains pending.

## Phase 9 — Event Review

[Open bilingual event review](https://joakofg7.github.io/player-similarity-engine/event-review.html?lang=en) · [Pilot findings / methodology](docs/event_review_methodology.md) · [Audit](snapshot/phase9/event_review_audit.json) · [Test log](snapshot/phase9/test_results.txt)

The fixed Phase 8 forward case now includes 777 admissible recorded actions from 14 player-fixture records (7 profiles, 13 distinct fixtures). Compare Firmino with the six profiles in a chronological, fixture-linked action ledger and pitch map; change home/away and action filters, highlight an event and export traceable local evidence. In the four pilot fixtures, Firmino records 34.50 passes/90 and 8.00 aerial duels/90; Rodrigo records 28.95 and 2.11, with more non-penalty shots (3.16 vs 2.00 per 90). These are descriptive sample differences, not verified tactical roles or a new model ranking. No videos or independent scout ratings are claimed.

## Phase 8 — Scouting Casebook

[Open bilingual casebook](https://joakofg7.github.io/player-similarity-engine/cases.html?lang=en) · [Temporal methodology](docs/casebook_methodology.md) · [Audit](snapshot/phase8/casebook_audit.json) · [Test log](snapshot/phase8/test_results.txt)

A chronological split at 1 January 2018 fits the role-specific model only on the opening period (1,415 profiles); 1,124 player-club profiles meet the evaluation gate in both windows. Mean exact top-five identity overlap for the common cohort is 7.12% DEF, 10.36% MID and 15.75% FWD (chance expectations 1.09%, 1.14%, 2.22%). This is useful evidence of instability, not sporting validation. Three anchor cases (Hummels, Modrić, Firmino) include the initial shortlist, later identity ranks, median-rank contrast, source-linked fixture plan, 108 event-clock cues and a rank-blind local review worksheet. No human video ratings have been issued.

## Phase 7 — real league data

[Open real-data dashboard](https://joakofg7.github.io/player-similarity-engine/) · [Fictional demo archive](https://joakofg7.github.io/player-similarity-engine/demo.html) · [League methodology](docs/league_methodology.md) · [Audit](snapshot/phase7/league_audit.json) · [Attribution and licence](docs/league-data/NOTICE.md)

Wyscout/Pappalardo & Massucco, 2017/18: 1,826 league fixtures, 3,071,395 source events, 1,499 eligible profiles (1,492 distinct identities). The source catalogue provides three broad outfield role groups; this model does not infer a player's tactical role. The new data model is independent of StatsBomb. Nine team-match records with invalid or missing substitution information are excluded. This is historical exploratory analysis, not a current recruitment recommendation.

```bash
pip install -r requirements-phase4.txt
python -m pse.league --download
python -m pse.league_dashboard
python -m unittest discover -s tests -p test_league.py -v
```

## Phase 6 — interactive dashboard

[Open fictional demo archive](https://joakofg7.github.io/player-similarity-engine/demo.html) · [Dashboard documentation](docs/dashboard.md) · [Verification](snapshot/phase6/test_results.txt)

The bilingual, standalone application supports exact same-role retrieval, candidate filters, pairwise feature contributions and percentile profiles, PCA exploration, historical omission/stability evidence and CSV export. The public demo contains 108 **fictional** profiles and uses the same calculations as the private dashboard, not actual player data. The local historical build uses 305 eligible profiles; it verifies Phase 4/5 lineage before rendering.

```bash
pip install -r requirements-phase4.txt
python -m pse.dashboard --mode demo
python -m pse.dashboard --mode private
node tests/test_dashboard.js docs/demo.html
```

Activate GitHub Pages from `main`, folder `/docs`. Never publish the private HTML or player-level outputs.

## Phase 5 — implemented and executed

[Validation methodology](docs/validation.md) · [Aggregate audit](snapshot/phase5/validation_audit.json) · [Test log](snapshot/phase5/test_results.txt)

Reconciles match-role records with original feature totals, recomputes reduced queries from summed counts and actual exposure, excludes the query identity and measures top-five identity overlap under match omissions, two-sided perturbation and feature-block changes. Train-only feature fitting and scaling additionally assess same-player retrieval across tournaments in the same role (a separate diagnostic, not operational KNN).

| Test | Mean top-5 overlap / retrieval |
|---|---:|
| Omit one query match (1,305 valid of 1,324) | 69.1% |
| Strict subset, >=270 minutes and 3 matches (831 omissions) | 76.8% |
| Two-sided match omissions (5,973 evaluated query trials) | 54.9% |
| Increase/decrease one block weight by 50% (2,714 scenarios) | 89.3% |
| Remove an entire action block (1,357 scenarios) | 66.4% |
| Same identity across tournaments (58 directional queries, 29 identities) | 32.8% (uniform baseline 16.6%) |

The first result varies meaningfully with the historical sample. The top-five match-omission results are per-query means summarized over profiles; the identity-retrieval figure is a distinct diagnostic, not a model accuracy measure. The 19/19 computational acceptance checks and 57/57 cumulative automated tests passed, and the private case-review generator provides evidence and a qualitative review worksheet, not verified video assessments.

```bash
python -m pse.validation --phase1 output/phase1 --phase2 output/phase2 --out output/phase5
python -m pse.case_review --case PLAYER_ID:TOURNAMENT:ROLE
```

Individual rankings, omissions and case dossiers stay local; only aggregate audit evidence is published.

## Phase 4 — implemented and executed

[Methodology and acceptance policy](docs/archetypes_pca.md) · [Aggregate audit](snapshot/phase4/archetype_audit.json) · [Test log](snapshot/phase4/test_results.txt)

Role-specific PCA uses the same weighted geometry as exact KNN. The private bilingual HTML explorer shows fixed coordinates, filters and a visible warning that 2D is not exact search. K-means tested k=2–5 in five roles, with a conservative minimum cohort of 25 distinct player identities, minimum group sizes, silhouette >=0.25, and 30 identity-grouped subsamples testing stability. The 16-player CM cohort was not clustered.

**81/81 computational checks and 49/49 cumulative automated tests passed; zero of the 20 tested candidate clusterings passed the complete acceptance policy.** No player has been assigned an accepted archetype. The result is deliberately retained rather than lowering the thresholds retrospectively.

| Role | PCA variance in 2D | Mean top-5 distinct-neighbour recall in 2D |
|---|---:|---:|
| CB | 58.8% | 35.8% |
| FB | 58.7% | 42.4% |
| DM | 55.2% | 43.5% |
| CM | 88.6% | 88.8% |
| W | 63.6% | 61.3% |
| ST | 61.0% | 64.0% |

These are projection diagnostics, not predictive accuracy. Use full-dimensional KNN for ranking.

```bash
python -m pip install -r requirements-phase4.txt
python -m pse.archetypes --phase2 output/phase2 --out output/phase4
python -m pse.pca_view --phase4 output/phase4 --out output/phase4/pca_explorer.html
```

Open the generated HTML locally. Do not commit the individual projections, fitted models or preview. Code and aggregate evidence only.

## Phase 3 — implemented and executed

[Retrieval methodology](docs/similarity_engine.md) · [Aggregate retrieval audit](snapshot/phase3/retrieval_audit.json) · [Test log](snapshot/phase3/test_results.txt)

Exact weighted Euclidean neighbours within a role, with complete query identity exclusion and one best eligible profile per distinct player by default. Tournament, selection ID and minutes filters apply before ranking; neither weights nor closeness percentiles refit after filtering. Each neighbour includes feature/block squared contributions, normalized and raw values, clipping flags and separate performance context. The closeness percentile is a midrank against distinct-player pair distances in the full role cohort — **not a probability or a talent score**.

All **19/19 retrieval checks** passed for **305 queries and 20,794 directed candidate pairs**, and all **39/39 cumulative automated tests** passed (including real-data tests). Every query has at least five distinct candidates before additional filters. The real sample is the FIFA World Cup 2022 and UEFA Euro 2024; this audit validates computation, not scouting quality. Individual profiles and rankings remain local.

```bash
python -m pse.similarity --phase2 output/phase2 find --role DM --tournament euro-2024
python -m pse.similarity --phase2 output/phase2 neighbors --player-id PLAYER_ID --role DM --tournament euro-2024 --k 5
python -m pse.retrieval_audit --phase2 output/phase2 --out output/phase3
PSE_PHASE1=output/phase1 PSE_PHASE2=output/phase2 python -m unittest discover -s tests -v
```

Replace PLAYER_ID with a returned eligible ID. The real-cache tests additionally require the paths below.

## Phase 2 — implemented and executed

[Feature preparation methodology](docs/feature_preparation.md) · [Aggregate quality and correlation audit](snapshot/phase2/quality_report.json) · [Full real-data test log](snapshot/phase2/test_results.txt)

The exact Phase 1 feature export was rebuilt from the same pinned revision and its CSV hashes matched the original published audit. The 305 eligible profiles (272 distinct player IDs) remain intact. Role-specific candidate priorities, coverage and variation screens, Spearman redundancy pruning, robust clipping and normalisation, and equal-weight action blocks are now frozen for future retrieval.

| Role | Profiles | Selected dimensions |
|---|---:|---:|
| CB | 106 | 8 |
| FB | 75 | 8 |
| DM | 46 | 7 |
| CM | 16 | 4 |
| W | 32 | 8 |
| ST | 30 | 7 |

42 of 84 role-feature combinations retained (16 distinct feature definitions); nine redundant candidates rejected, 33 not retained by priority/cap. All **23/23 quality checks** pass and **28/28 tests** pass across both phases, including deterministic rebuilds with real data. The normalized reference median is zero and IQR one; no selected raw or normalized Spearman pair exceeds the 0.85 exclusion threshold. Explicit performance context is separate from style, preserving 217 missing dribble completion percentages. Completed progressive action rates still depend on execution and context.

```bash
python -m pse.prepare --phase1 output/phase1 --out output/phase2
PSE_PHASE1=output/phase1 python -m unittest discover -s tests -v
```

PowerShell: `$env:PSE_PHASE1 = "output/phase1"`. See the methodology for combined Phase 1 + Phase 2 tests, weighting and limitations. The fitted vectors remain private; the public snapshot contains aggregate diagnostics only.

## Actual validated build

Data: [StatsBomb Open Data](https://github.com/hudl/open-data), pinned to revision `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`. Reuses verified source caches from [Football Data Platform](https://github.com/joakofg7/football-data-platform).

| Coverage | Observed |
|---|---:|
| Historical tournaments | FIFA World Cup 2022 and UEFA Euro 2024 |
| Matches (including 10 with extra time) | 115 |
| Verified source files | 234 |
| Raw events | 422,561 |
| Feature-event candidates attributed to exposure | 291,056 / 291,056 |
| Players with reconstructed exposure (distinct provider IDs) | 1,021 |
| Player–tournament–team–role profiles | 1,932 |
| Player–match–team–role rows | 4,307 |
| Candidate profiles after exposure/cohort rules | 305 |
| Distinct eligible player IDs | 272 |
| Data-quality checks | 25/25 |
| Automated acceptance tests | 15/15, including two deterministic real-cache rebuilds |

A player can appear in more than one tournament or more than one role; profiles are not counts of unique people. No age, current club, price, contract, tracking or injury data are inferred.

### Eligible model cohorts (exploratory threshold, not quality)

| Role | Eligible profiles |
|---|---:|
| Centre-back (CB) | 106 |
| Full-back / wing-back (FB) | 75 |
| Defensive midfield (DM) | 46 |
| Central midfield (CM) | 16 |
| Wide midfielder / winger (W) | 32 |
| Striker (ST) | 30 |

Attacking midfield (AM) has nine exposure-qualified profiles, below the pooled minimum of ten; goalkeepers are excluded from first-model eligibility. Those records remain in the private exports. Small role cohorts will require extra caution, feature selection and sensitivity testing.

## Engineering architecture

```mermaid
flowchart LR
 A[Verified StatsBomb source cache] --> B[Chronological lineup state]
 B --> C[Position-specific exposure]
 A --> D[Feature event extraction]
 C --> E[Player-match-role mart]
 D --> E
 E --> F[Player-tournament-role mart]
 F --> G{25 quality checks}
 G -->|Pass| H[Private features and public quality evidence]
 H --> I[Exact KNN / weighted PCA / guarded clustering]
```

- Verify manifest revision, file sizes and SHA-256, fixture/team coverage, event uniqueness and baseline match/shot/pass counts.
- Reconstruct active positions from Starting XI, substitution, tactical-shift, temporary-off/on and red-card events, ordered by period-relative time. Include recorded added time and extra time; exclude period 5.
- Compare reconstruction with the independent lineup segments. 76 player-roster entries contained invalid negative/overlapping source intervals, so those segments are not used to calculate minutes. 17 otherwise valid lineup durations differ by more than three seconds. Five tactical diagrams disagree with registered-player membership; diagrams never create or remove slots.
- Compute 27 candidate rate/percentage columns for distribution, progression, carrying, dribbling, non-penalty shooting and defensive event activity. Retain raw counts and actual denominators; percentage values with too few observations stay missing.
- Gate candidate profiles at >=270 minutes in the **same role**, >=3 matches with exposure in that role, and >=10 eligible profiles in the pooled role cohort. This is a conservative exploration rule, not a validated threshold.

## Reproduce locally

Python 3.11+ (validated on Python 3.12); phases 1–3 are standard library only. Phase 4 uses optional pinned dependencies in `requirements-phase4.txt`. The source caches are external, never committed here. If you already built Football Data Platform, use its existing raw directories. Otherwise clone that companion repository, then acquire its pinned sources. For example, from the Football Data Platform repository:

```bash
python -m fdp fetch --raw data/raw/world-cup
python -m fdp.platform run --config configs/euro-2024.json --raw data/raw/euro-2024
```

Then, in this repository (assuming sibling directories):

```bash
python -m pse.build --world-cup ../football-data-platform/data/raw/world-cup --euro ../football-data-platform/data/raw/euro-2024
python -m unittest discover -s tests -v
```

If your World Cup cache lives at `data/raw` instead, point `--world-cup` at that directory. The pinned real-cache test is opt-in:

```bash
PSE_WORLD_CUP=../football-data-platform/data/raw/world-cup PSE_EURO=../football-data-platform/data/raw/euro-2024 python -m unittest discover -s tests -v
```

PowerShell:

```powershell
$env:PSE_WORLD_CUP = "../football-data-platform/data/raw/world-cup"
$env:PSE_EURO = "../football-data-platform/data/raw/euro-2024"
python -m unittest discover -s tests -v
```

Outputs (local, ignored by Git):

- `output/phase1/player_match_role.csv` — exposure and event features for every observed match-role.
- `output/phase1/player_tournament_role.csv` — role-specific aggregated feature candidates and eligibility flags.
- `output/phase1/quality_report.json` — controls, diagnostics, lineage, and exact SHA-256 of exports. Treat outputs as usable only when the report passes and export hashes match. The published `snapshot/` contains aggregate evidence, not player-level CSVs.

Unit tests require no source data; CI runs these by default. The integration test validates both actual caches and two identical rebuilds when paths are configured.

## Roadmap

1. Auditable historical source, time exposure, role-specific feature store — **implemented and executed**.
2. Role-specific feature selection, missingness and robust normalisation, style vs performance separation — **implemented and executed**.
3. Nearest-neighbour engine, distance decomposition, exclusion of the query player's other profiles — **implemented and executed**.
4. Clustering and PCA for exploration; identity resampling and projection diagnostics — **implemented and executed (no clustering candidate accepted)**.
5. Historical match/exposure and weight sensitivity, train-only cross-tournament identity retrieval, statistical case dossiers — **implemented and executed**; human qualitative/video review remains pending.
6. Bilingual standalone application — **implemented and computationally tested**; archived synthetic demo and private StatsBomb historical edition.
7. European League Edition — **implemented and validated computationally** using CC BY 4.0 Wyscout 2017/18 data; qualitative validation and contemporary seasons remain pending.

## Data terms and limitations

StatsBomb Open Data is attributed as the source; see [provider's terms](https://github.com/hudl/open-data#terms--conditions). Where public football analysis is displayed, it must credit the provider and follow its attribution instructions, including logo display. The MIT licence covers original code, not third-party source data, derived player exports or marks. This repository releases original code, aggregate audit evidence, a fictional demo, and derived 2017/18 Wyscout season profiles with CC BY 4.0 attribution. No raw event or roster files, player-match exports or individual StatsBomb profiles are distributed. No connection to a club or endorsement is implied. Historical international tournaments are short and context-dependent; event counts are not tracking or complete scouting evidence. See [methodology](docs/methodology.md).
