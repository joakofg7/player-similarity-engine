# Player Similarity Engine

**Lab 09 · Football Intelligence — Phase 4: weighted PCA and conservative exploratory archetype analysis.**  
Independent educational portfolio project by Joaquín Ferraro Gutiérrez.

[Español](README_ES.md) · [Feature definitions and methodology](docs/methodology.md) · [Real-data quality evidence](snapshot/quality_report.json) · [Test log](snapshot/test_results.txt)

The objective is to retrieve comparable footballers by their observed playing profile, not to predict quality, identify guaranteed transfers or rank players across positions. This release adds role-specific weighted PCA and a guarded K-means analysis to the exact, explainable KNN engine. **A private PCA preview is available; football-validity assessment and the public dashboard remain pending.**

![StatsBomb source attribution](assets/statsbomb-logo-compact.png)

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
5. Validation against historical examples and robustness to match/role exposure.
6. Bilingual standalone application and portfolio integration, subject to data rights and validation.

## Data terms and limitations

StatsBomb Open Data is attributed as the source; see [provider's terms](https://github.com/hudl/open-data#terms--conditions). Where public football analysis is displayed, it must credit the provider and follow its attribution instructions, including logo display. The MIT licence covers original code, not third-party source data, derived player exports or marks. This repository releases code and aggregate audit evidence only. No raw event, roster, player-match or player-feature files are distributed. No connection to a club or endorsement is implied. Historical international tournaments are short and context-dependent; event counts are not tracking or complete scouting evidence. See [methodology](docs/methodology.md).
