# Phase 8 · Scouting Casebook — temporal replication and rank-blind review

[Open Casebook](https://joakofg7.github.io/player-similarity-engine/cases.html) · [Full-season engine](https://joakofg7.github.io/player-similarity-engine/) · [Machine-readable audit](../snapshot/phase8/casebook_audit.json)

## Scope / Alcance

ES: esta fase evalúa si los vecinos estadísticos mantienen su posición relativa a lo largo de una temporada histórica. No evalúa la calidad de futbolistas, el éxito de un fichaje ni la concordancia con scouts. La revisión de vídeo sigue pendiente. Los partidos y métricas proceden de la misma edición pública de Wyscout/Pappalardo y Massucco (2019), 2017/18, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); los enlaces de vídeo y crónicas pertenecen a sus titulares. No se alojan ni reproducen vídeos de terceros.

EN: this phase tests temporal persistence of exact neighbours in the historical league dataset, not talent, successful recruitment, nor independent scout agreement. Full-match video labels remain pending. The published full-season engine is unchanged apart from navigation. No private StatsBomb records are included; no third-party video is hosted or copied.

## Frozen chronological protocol

1. Before evaluating neighbours, choose three anchors representing different catalogue groups: Mats Hummels (DEF, Bayern), Luka Modrić (MID, Real Madrid), Roberto Firmino (FWD, Liverpool). The role briefs are hypotheses to review, not inferred fine-grained tactical labels.
2. Split the pinned fixture inventory at **2018-01-01 00:00:00 UTC**, using actual match date, not nominal round: 909 matches before and 917 afterwards. Nine invalid team-match observations remain excluded under the Phase 7 rules, not imputed.
3. For each player-club-league-role profile, require at least 450 nominal minutes and 5 positive-exposure appearances **per period**. Aggregate counts before calculating rates. Use Phase 7 definitions, eligibility, geometry, and source position caveats; do not infer tactical position or pressure from event counts.
4. Learn role features, transforms, clipping bounds, scalers and weights **only from first-period eligible profiles**. Retrieve exact distinct-identity nearest neighbours from all eligible first-period profiles, with the entire reference identity excluded. No second-period values inform the choice. Median-rank comparison profile is selected by the fixed lower-middle rank of the full first-period distinct-identity list, independently of second-period performance; it is not assumed to be a negative truth label.
5. Freeze the first-period transform and weights. For global replication, restrict to player-club profiles with valid measurements in both windows. Re-rank the common set separately in each period; compare top-five identity lists. This common-set comparison is retrospective (future availability is known only at evaluation), not a prospective shortlist. The original, unrestricted opening-window top five is also evaluated for second-period identity availability and recovery. Club availability is separately shown for each case. No distance cut-off is tuned post hoc.
6. The chance benchmark assumes an independently uniform random top-five set drawn without replacement from the eligible distinct candidate identities. Expected overlap fraction is 5 / N, with N excluding the reference. This is not a trained competing model; no inferential p-values or claim of scout-level accuracy.
7. For video review: use the first chronological qualifying home and away match in the second window for each selected player-club (≥60 nominal minutes). This is a fixed fixture selection, not hand-picked successes. If suitable footage cannot be found, record the missing evidence. The first qualifying event of each predeclared type in those matches is supplied only as a **match-clock navigation cue**, not a video timestamp or an analyst judgement. Cues are drawn from provider event labels, with the same nominal time interval and one-minute tolerance; not an exhaustive sample or off-ball evidence. Highlights assist navigation but do not substitute for full games.

## Results / Resultados

| Catalogue role | First-window profiles | Common profiles | Top-5 mean overlap (common cohorts) | Chance expectation | Zero-overlap queries | Original top-5 recovered |
|---|---:|---:|---:|---:|---:|---:|
| DEF | 566 | 458 | 7.12% | 1.09% | 70.31% | 5.94% |
| MID | 546 | 440 | 10.36% | 1.14% | 57.95% | 9.14% |
| FWD | 303 | 226 | 15.75% | 2.22% | 43.81% | 13.54% |
| Total profiles | 1,415 | 1,124 | — | — | — | — |

The exact top five is **unstable within the historical season** even though it recurs more often than simple chance. 42 player-fixture review records have 108 event-clock cues. The strongest conclusion is to use the engine for hypothesis generation rather than automatic replacement. The audit reports further availability, median overlap, top-one agreement, and the frozen scalers. It does not claim that a similar style must have an identical rank at different clubs, or that a rank change implies deterioration.

| Anchor | First-period nearest candidate | Second-period identity rank (common cohort) | Original top-five identities retained in second top five |
|---|---|---:|---:|
| Mats Hummels | Sergio Ramos | 19 | 0/5 |
| Luka Modrić | Thiago Alcântara | 11 | 1/5 |
| Roberto Firmino | Rodrigo (Valencia) | 4 | 3/5 |

## Review workflow / Protocolo cualitativo

- Select the case and an alphabetical candidate in the rank-blind view (five retrieved candidates, plus the median-rank contrast). Identities are visible to locate footage, while model positions and distances are hidden. The human reviewer should not open the ranking before recording evidence; if they do, the exported worksheet records that the ranking was seen. To avoid confirmation bias, ideally an independent reviewer who has not used the ranking conducts the assessment. This is a rank-blind UI, not an experiment that has already been completed.
- Inspect at least two full matches of the reference and candidate, preferably the provided home/away records. Evaluate four role-specific tactical dimensions (ordinal 1–5, N/A if not observable). Document match, time, situation, both positive and negative evidence; use open-play and off-ball observations, not highlights alone. Rate tactical resemblance, not talent.
- Export a local JSON worksheet. A worksheet is marked complete only after both two-match checks, three rated dimensions, and notes with time identifiers are entered. A completed worksheet is still a self-reported review, not a statistically independent study. It is not uploaded and does not change model ranks. No fabricated ratings, reviewers, game sequences or video validation are published.
- **Future acceptance**: recruit independent analysts; freeze the cases and comparison selection; review rank-blind; examine candidate-versus-control agreement and discordant examples before setting any sporting acceptance criteria. More cases and independent-season/league tests are needed.

## External context and provenance

The UI has explicit links to verified source pages: an official Bundesliga contextual description for Hummels; UEFA technical reports on Madrid (including an earlier season for Ramos and Champions League for Modrić); FC Bayern's report of Thiago's league game; Coaches' Voice's retrospective Liverpool analysis; LALIGA's analysis of Marcelino's Valencia; contemporaneous RTVE reports. These are contextual reading, **not proof** of candidate equivalence. There are also official highlight links and a LALIGA full-match link to the identified Real Madrid–Real Sociedad fixture. Access to footage may vary by region, subscription and rights availability. All independent links are enumerated in `web/casebook_sources.json` and the audit. No full-match visual assessment has been conducted.

## Reproduce

```bash
pip install -r requirements-phase4.txt
python -m pse.league_casebook
python -m pse.league_casebook_publish
python -m unittest discover -s tests -p test_casebook.py -v
```

The raw dataset must be present in `data/wyscout/raw` and pass the pinned manifest verification from Phase 7 (run `python -m pse.league --download` to acquire if needed). The casebook and public audit contain derived profile-level observations and navigation cues, not full raw event arrays. The sources JSON stores only links and short original paraphrases.

## Follow-up · Phase 9

[Event Review](https://joakofg7.github.io/player-similarity-engine/event-review.html) extends the frozen forward case using 777 recorded actions from its preselected home/away fixtures. See the [event review methodology and sample findings](event_review_methodology.md). No full-match visual assessment or independent labels have been obtained; the Phase 8 model and ranking remain unchanged.
