# Independent validation / Validación independiente · Phase 11

[Interactive explorer / Explorador](https://joakofg7.github.io/player-similarity-engine/transfer.html) · [Audit / Auditoría](../snapshot/phase11/transfer_audit.json)

## English

### Held-out match domain, not a second league season

The public dataset covers the 2017/18 European top-five leagues, the 2018 World Cup and Euro 2016 ([Pappalardo and Massucco, CC BY 4.0, data DOI](https://doi.org/10.6084/m9.figshare.c.4415000.v5); [paper](https://doi.org/10.1038/s41597-019-0247-7)). No compatible open second **league** season was identified in this release. The world tournament is an independent match sample after the club season, not an independent provider or participant population. Euro 2016 predates training and is only a retrospective stress test. Raw files stay local; published values are derived. See [attribution](league-data/NOTICE.md).

### Frozen design (defined before calculation)

- Use the feature specification, scales, weights and ridge coefficients from the historical Phase 10 fit on 1,412 opening-window league profiles. Verify all source and derived-file hashes. No use of international outcomes, re-selection, tuning or fitting.
- Club reference: Phase 10 second half of 2017/18, minimum 450 nominal minutes and five matches, already valid in the first half. If a player has several such clubs, select the maximum second-half exposure, then maximum first-half exposure, then stable source keys. This selects 1,119 source identities without looking at the target. Domestic indicators and administrative home status do not apply comparably to international tournaments.
- Use identical Wyscout ID and catalogue role. Regulation-time extraction uses the same event, lineup, exposure and metric rules as the league code. Validate competition, season, match inventory, team identity, event accounting and date range. Explicitly exclude extra-time and penalty shootout events and stoppage time; nominal exposure capped at 90 minutes. Both teams' contexts must be available; each player's own contributions are removed from teammate context. No target club mapping from name, market value or external provider.
- Pre-specified international gates: primary ≥270 nominal minutes AND ≥3 matches (attainable in group stage); broad ≥180 AND ≥2; strict ≥450 AND ≥5. Apply thresholds uniformly to both model spaces before calculating distances. Every evaluation uses the same common player identities, not the entire market. Within each role, no top-five statistic when n≤5.
- Original space: frozen baseline feature vector. Context-neutral space: use Phase 10's frozen ridge coefficients and training context means. Replace the source and target home-share and all five league indicators with their frozen training means (zero standardized value); otherwise keep six observed teammate/opponent context values. Subtract the frozen prediction without changing any coefficients, feature scales or weights. This handling of unseen competition/context is a prespecified **neutral variant**, not an exact replay of Phase 10 league-adjusted distances.
- Weighted Euclidean distance with stable identity tie-break. Within each domain, find five neighbours excluding the query and measure mean intersection / 5. For identity recovery, query the international vector against the common club index **including the same identity**; report rank, top 1/5/10 and reciprocal rank. Uniform random identity chance is 5/(n−1) for neighbour overlap and min(5,n)/n for identity top 5. These are descriptive theoretical baselines, not p-values.
- Record clipping outside the frozen feature transform bounds. Context estimates are whole-fixture event proxies, not exact simultaneous opportunities, possession, tracking or league strength. No scout labels or completed video review. Home designation is administrative.

### Main results

World Cup: 64 matches / 101,759 source events, of which 88,434 eligible outfield events; 2,583 extra-time/shootout events excluded. Euro: 51 matches / 78,140 source events, 68,921 eligible outfield events; 2,324 extra-time/shootout events excluded. All 2,906 positive outfield player-match records had valid paired context; other event exclusions are itemized in the audit. Primary target exposure/feature-complete profiles: 198 and 175 respectively; common identities 109 and 80. The overall statistics weight each evaluable player equally across roles.

| Tournament / Role | Common | Neighbour overlap original | Neutral context | Uniform chance | Identity top 5 original | Neutral context | Uniform chance |
|---|---:|---:|---:|---:|---:|---:|---:|
| World Cup DEF | 43 | 23.26% | 21.40% | 11.90% | 34.88% | 16.28% | 11.63% |
| World Cup MID | 43 | 27.44% | 20.93% | 11.90% | 51.16% | 44.19% | 11.63% |
| World Cup FWD | 23 | 36.52% | 39.13% | 22.73% | 69.57% | 69.57% | 21.74% |
| **World Cup overall** | **109** | **27.71%** | **24.95%** | **14.19%** | **48.62%** | **38.53%** | **13.76%** |
| Euro DEF | 34 | 25.29% | 18.24% | 15.15% | 52.94% | 38.24% | 14.71% |
| Euro MID | 35 | 27.43% | 30.86% | 14.71% | 42.86% | 34.29% | 14.29% |
| Euro FWD | 11 | 65.45% | 56.36% | 50.00% | 72.73% | 81.82% | 45.45% |
| **Euro overall** | **80** | **31.75%** | **29.00%** | **19.75%** | **51.25%** | **42.50%** | **18.75%** |

World Cup Modrić: 605 nominal minutes, seven matches; same-identity rank #20 original and #26 neutral context within 43 eligible midfielders. Hummels has 180 minutes in two matches: broad gate only. Firmino and Rodrigo do not meet the broad paired eligibility rule in this sample. No missing player is assigned a rank or reconstructed from highlights.

The broad gate gives 140 common World Cup identities and 94 Euro identities. Strict gate gives 33 and 19; only 15 of the latter belong to roles with ≥6 identities. Euro strict defenders n=6 imply 100% chance neighbour overlap, therefore this apparent persistence provides no discrimination. World Cup primary defenders have 24.71% of target raw feature values outside original training transform clip boundaries (versus 13.37% in club); clipping is a reminder of distribution shift.

### Decision

Retain the original engine. The context-neutral variant performs worse on the two pooled primary metrics in both tournaments, although forward persistence improves for the World Cup and outcomes vary by role/gate. The metrics do not establish tactical equivalence or future recruitment success. Different candidate pools make cross-tournament and cross-gate comparisons descriptive; small samples and retrospective common selection inflate chance. A second league season and independent scout/video labels remain pending. Do not tune on these tournaments and call them independent again.

## Español

### Diseño

Los 115 partidos internacionales (64 Mundial 2018 y 51 Eurocopa 2016, misma fuente Wyscout bajo CC BY 4.0) no intervienen en el entrenamiento. El Mundial es posterior a la liga; la Eurocopa anterior, por lo que solo sirve como contraste retrospectivo. No es otra temporada completa de clubes ni otro proveedor. La fase 10 queda congelada: métricas, escalas, pesos y regresión ridge ajustada exclusivamente antes del 1/1/2018.

Se utiliza la segunda mitad de liga como perfil conocido, seleccionando por exposición sin mirar el torneo. Se vincula por ID Wyscout y posición de catálogo, nunca por nombre. Los minutos se limitan a 90 nominales por partido y se excluyen prórroga, tanda y descuento según reglas de la fuente. El contexto requiere las dos partes; se resta la aportación del jugador de sus compañeros. Las tres puertas se fijan antes de evaluar: 270 min y 3 partidos (principal), 180 y 2 (amplia), 450 y 5 (estricta). En selección la localía es administrativa; los cinco indicadores de liga y la localía se neutralizan en ambos dominios con sus medias congeladas. Se conserva el descuento de los seis indicadores de compañeros y rivales, sin recalibrar nada. Es una variante de transferencia, no una réplica exacta del ajuste de liga.

### Interpretación

La tabla anterior presenta las métricas por posición y agregadas, con referencias de azar uniforme:

- **Persistencia:** coincidencia de los cinco vecinos al pasar de club a selección, excluyendo al propio jugador.
- **Recuperación:** el jugador consultado desde selección aparece entre los cinco perfiles más próximos de club, permitiendo su propia identidad. Los candidatos son las identidades comparables de la misma posición; no todo el universo del mercado.
- Mundial: sobre 109 identidades, persistencia 27,71% → 24,95% y recuperación 48,62% → 38,53%. Eurocopa: sobre 80, 31,75% → 29,00% y 51,25% → 42,50%. No son porcentajes de acierto en fichajes.
- Modrić en el Mundial (605 minutos, siete partidos): recuperación de identidad #20 en el original y #26 con contexto neutral; Hummels solo cumple puerta amplia. Firmino y Rodrigo no son elegibles en la muestra común con ninguno de los umbrales.
- Puerta estricta: 33 identidades en el Mundial y 19 en la Eurocopa (15 evaluables por tamaño de grupo). Seis defensas en la Eurocopa implican 100% de coincidencia esperada por azar: no es una buena prueba discriminante.
- La mayor proporción de métricas recortadas en defensas del Mundial respecto a la liga indica desplazamiento de distribución; no se reajusta su escala.

**Decisión:** conservar el modelo original como referencia; el contexto neutral queda como comparación experimental. No hay evidencia de que represente una mejora general, ni verificación futbolística mediante vídeo. Queda pendiente una segunda temporada de liga con definiciones compatibles y etiquetas de scouts independientes.

## Reproduction / Reproducción

From repository root, pinned CC BY 4.0 Wyscout source and Phase 10 public artifacts available:
```bash
pip install -r requirements-phase4.txt
python -m pse.league_transfer
python -m pse.league_transfer_publish
python -m unittest discover -s tests -p test_transfer.py -v
node tests/test_transfer.js
```

All calculations are retrospective. The audit includes source-file checksums, frozen Phase 10 audit hash, accounting, gates, role metrics, primary player-level ranks and publication manifest.
