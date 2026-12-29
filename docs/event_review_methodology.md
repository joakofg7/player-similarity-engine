# Phase 9 · Event Review — historical forward pilot

[Open Event Review (ES)](https://joakofg7.github.io/player-similarity-engine/event-review.html?lang=es) · [EN](https://joakofg7.github.io/player-similarity-engine/event-review.html?lang=en) · [Scouting Casebook](https://joakofg7.github.io/player-similarity-engine/cases.html) · [Audit](../snapshot/phase9/event_review_audit.json)

## Scope / Alcance

ES: sin acceso al vídeo completo, no se simula una revisión visual. Esta capa explora las acciones **registradas** de los partidos ya seleccionados para el caso de delantero asociativo de la fase 8. Firmino–Rodrigo es un piloto exploratorio elegido después de conocer el ranking; no constituye una evaluación ciega, independiente, de calidad o de éxito de fichaje. El algoritmo y sus rangos no han cambiado.

EN: without full-match video access, no visual review is simulated. This layer examines **recorded events** from the Phase 8 forward case's already-selected fixtures. Firmino–Rodrigo is an exploratory pilot chosen after seeing the ranking; it does not establish blinded independent agreement, player quality or recruitment success. The model and rankings remain unchanged.

## Evidence selection / Selección

- The reference (Roberto Firmino), five initial neighbours and the median-rank comparison profile from Phase 8. The comparison selector lists the six profiles alphabetically and does not display rank. The pilot opens with Rodrigo for usability; neither the model's ranks nor a quantitative scouting score are inferred from the explorer.
- Two previously fixed holdout fixtures per profile: first qualifying home and away league match from 1 January 2018, at least 60 nominal minutes. No result-based fixture substitution. Profiles remain tied to their specific player/club IDs; fixture IDs and event IDs are retained for audit.
- 14 player-fixture records, 13 distinct fixtures, 7 profiles. The 854 source rows for these player/fixture combinations reconcile to 777 admissible events, 35 outside regulation time and 42 other event types. No rows were removed by the nominal-exposure tolerance in this subset.
- Admissible event categories (Wyscout IDs): duel (1), other on-ball action (7), pass (8), non-penalty shot (10). Same regulation clock, nominal minutes, profile eligibility and ±1-minute exposure tolerance as Phase 7/8. This is a selected subset, not the complete event feed, possession chain, player tracking or video.
- Both halves keep provider half-clock seconds, event ID and original event/subevent IDs. The UI displays floor(second) + 45 min in the second half: this is **match clock**, not video time. Map starts are valid source coordinates on a 0–100 grid, relative to the team's attacking direction; end coordinates are included for passes only. Numeric field bounds are not proof of semantic coordinate quality. No interpolation or inferring unobserved positions. The pitch's dimensions are schematic.
- Pass accuracy uses unambiguous source tags (1801 xor 1802); both or neither is not counted in the denominator. Progressive pass is the same geometric Δx ≥10 rule, not a provider label or possession-value measure. Percentage progressive uses valid pass geometry; own-half origin share uses valid pass origins (x <50). Rate metrics divide summed counts by summed nominal minutes ×90. Wide-action share uses y≤20 or y≥80; mean longitudinal location is the event-origin mean, not a tracking position. Key/assist label is either tag 301 or 302 on a pass, not an independently coded creative-action tally.
- The underlying dataset is open Wyscout / Pappalardo & Massucco, 2019, CC BY 4.0, with pinned checksums. The compact excerpt includes IDs, clock, categories, position coordinates and tags, transformed into the explicit field schema. No original archive, proprietary footage or individual StatsBomb profiles is distributed. The summary and charts use only selected source rows.

## Pilot: Firmino vs Rodrigo — sample-only, retrospective

| Selected fixture | Date | Nominal minutes | Eligible events | Open-play passes | Non-penalty shots | Aerial duels |
|---|---|---:|---:|---:|---:|---:|
| Liverpool 4–3 Manchester City (Firmino) | 2018-01-14 | 90 | 69 | 33 | 2 | 11 |
| Swansea City 1–0 Liverpool (Firmino) | 2018-01-22 | 90 | 63 | 36 | 2 | 5 |
| Valencia 2–1 Girona (Rodrigo) | 2018-01-06 | 90 | 38 | 17 | 4 | 2 |
| Deportivo La Coruña 1–2 Valencia (Rodrigo) | 2018-01-13 | 81 | 69 | 38 | 2 | 2 |

| Two-match sample | Firmino (180 min) | Rodrigo (171 min) | Massimo Coda (180 min; Phase 8 median-rank contrast) |
|---|---:|---:|---:|
| Recorded passes /90 | 34.50 | 28.95 | 11.00 |
| Accurate / unambiguous tagged passes | 51/69 (73.9%) | 45/55 (81.8%) | 18/22 (81.8%) |
| Progressive / geometrically valid passes | 16/69 (23.2%) | 10/55 (18.2%) | 8/22 (36.4%) |
| Own-half pass origins / located passes | 14/69 (20.3%) | 4/55 (7.3%) | 10/22 (45.5%) |
| Non-penalty shots /90 | 2.00 | 3.16 | 3.50 |
| Aerial duels /90 | 8.00 | 2.11 | 4.00 |
| Mean origin x (% attacking direction) | 65.2% | 67.4% | 64.1% |

### Lectura / interpretation

- ES: Firmino y Rodrigo muestran más volumen de pase que Coda en esta pequeña muestra, compatible con investigar su función asociativa. Firmino registra una mayor proporción de pases iniciados en campo propio y más duelos aéreos; Rodrigo registra más tiros y mayor acierto de pase. El volumen no demuestra superioridad ni sustituibilidad. Rodrigo pasa de 17 pases ante Girona a 38 ante Deportivo; el contexto de partido importa. Coda presenta una proporción mayor de pases progresivos, pero con menor volumen y solo 22 pases de geometría válida. No se convierte ningún indicador en una nota táctica. La muestra forma parte de la segunda ventana ya utilizada para el test temporal; no es una validación independiente ni una nueva predicción.
- EN: Firmino and Rodrigo have higher passing volume than Coda in this small sample, motivating further investigation of link play. Firmino records a larger share of own-half pass origins and more aerial duels; Rodrigo more shots and greater tagged pass accuracy. Volume does not establish quality or interchangeability. Rodrigo records 17 passes against Girona and 38 against Deportivo, illustrating match-context variation. Coda has a larger progressive-pass share but a substantially smaller denominator (22 geometrically valid passes). No metric is converted to a tactical grade. These matches belong to the already-used second window; this is not independent validation or a new prediction.

## Video pathway / Revisión visual pendiente

The explorer lists source reports and official highlight/replay links from Phase 8, not downloaded or embedded footage. The official Manchester City [Liverpool 4–3 City full replay](https://www.mancity.com/citytv/city-plus/liverpool-v-city-premier-league-2017-18-full-match-replay-63723679) is listed as a subscription service. No full match was viewed for this review. A human with authorised footage should locate event IDs by fixture and match clock, inspect complete sequences and off-ball behaviour, and use the casebook worksheet or an independent reviewer. Full-match video labels completed: **0**. Independent scout labels completed: **0**.

## Reproduction

```bash
pip install -r requirements-phase4.txt
python -m pse.league_casebook
python -m pse.league_event_review
python -m unittest discover -s tests -p test_event_review.py -v
node tests/test_event_review.js
```

The pinned raw dataset must be available locally (see Phase 7). The static explorer embeds a filtered, attributed subset and generates the evidence JSON within the browser; it does not send user data to a server. Action filters affect maps and ledgers, not the metrics calculated for the selected home/away/both sample. Exports label the filtered event subset separately from the all-eligible metrics.
