# Context-adjusted Player Similarity · Phase 10 / Fase 10

**Experimental comparison / Comparación experimental.** [Interactive explorer / Explorador](https://joakofg7.github.io/player-similarity-engine/context.html) · [Machine-readable audit / Auditoría](../snapshot/phase10/context_audit.json)

## English

### Design

Source: Pappalardo and Massucco, Wyscout public soccer event dataset, 2017/18, [data DOI](https://doi.org/10.6084/m9.figshare.c.4415000.v5), CC BY 4.0; [paper](https://doi.org/10.1038/s41597-019-0247-7). Only derived historical profile statistics are published. See [source attribution](league-data/NOTICE.md) and [original feature definitions](league_methodology.md).

We compare two weighted KNN retrieval spaces, holding the role, feature set, baseline feature scales, weights and eligible candidates fixed. Same chronological split as Phase 8 (1 January 2018 UTC); minimum 450 nominal minutes and five matches per profile/window; 1,412 opening profiles and 1,119 eligible in both halves. Nine fixtures have exclusions: 115 of 46,437 player-fixture exposure records are excluded because both sides' contexts are unavailable/invalid. The remaining records are 23,114 opening and 23,208 holdout. This explains the slightly different baseline compared with Phase 8.

For each player-fixture, aggregate eligible outfield events from the entire fixture, subtract the player's own contributions and nominal minutes from the team sum, then compute:
- peer and opponent open-play passes per 90 outfield player-minutes;
- peer and opponent long-pass share among passes with geometry;
- peer and opponent mean origin x among eligible located events (fraction of source-coordinate pitch length);
- home indicator.

Both sides require positive exposure and at least 20 geometric passes and 20 located events. Aggregate the seven match-context values using the player's nominal exposure as weights. Add five league one-hot indicators. These are opportunity proxies, not tracking data, exact co-presence, possession rates, league-strength coefficients or causal effects.

For each source role, fit the original feature specification in the opening window only. With standardized player-feature matrix Y, standardize context X using opening means and population deviations (constant columns use scale 1), clip context z values to ±3, and fit ridge with unpenalized intercept: mean squared prediction error plus 0.20 times squared coefficient norm. The fixed lambda was selected before evaluation, not optimized on the holdout. Apply the frozen fit to both windows and subtract the predicted standardized values from Y. Do not rescale residuals, change weights, or fit any parameters on holdout. Compare using weighted Euclidean distance, exclude the reference identity and deduplicate candidates by identity (closest profile). Distances are not probability or player-quality scores.

### Results

Common-cohort temporal top-five identity overlap (mean intersection / five):

| Role | Opening profiles | Common profiles | Baseline | Adjusted | Difference (pp) | Random identity expectation |
|---|---:|---:|---:|---:|---:|---:|
| DEF | 563 | 454 | 7.2247% | 5.3744% | −1.8503 | 1.1038% |
| MID | 546 | 440 | 10.4091% | 8.0455% | −2.3636 | 1.1390% |
| FWD | 303 | 225 | 16.0000% | 11.2889% | −4.7111 | 2.2321% |

Holdout agreement between the two spaces: 32.64%, 33.45%, 47.11% respectively. Theoretical chance assumes uniform sampling among eligible identities; it is descriptive, not a significance test. Initial top neighbours on the full opening sample change from Sergio Ramos to R. Thomas for Hummels, Thiago Alcântara to Iniesta for Modrić, and Rodrigo to Gerard Moreno for Firmino. The baseline Rodrigo later ranks fourth; the adjusted Gerard Moreno ranks 65th. These are candidate changes, not declarations of footballing equivalence.

**Decision:** retain the original full-season engine as primary and expose the adjusted space solely for sensitivity analysis. The adjustment decreases temporal persistence in every role. Persistence itself is not a measure of scouting validity. No claim that a particular player is superior, no independent scout labels, and zero completed video evaluations. The holdout has now been observed; further choices require a new independent dataset or season rather than tuning on it. Context may reflect teammates' response to a player and does not establish cause.

## Español

### Diseño y resultados

Misma fuente Wyscout (2017/18), CC BY 4.0, y metodología de eventos de la fase 7. Corte cronológico 1/1/2018 UTC; umbral 450 minutos nominales y cinco partidos por jugador-club y ventana. De 46.437 registros de exposición se incluyen 46.322 (23.114 iniciales y 23.208 posteriores); se excluyen 115 de nueve partidos por contexto incompleto. La cohorte difiere ligeramente de la fase 8 por este filtro adicional.

Calculamos los pases en juego abierto por 90 minutos nominales de jugador de campo, proporción de pases largos con geometría y coordenada x media del origen de los eventos localizados, para compañeros (restando al jugador consultado) y rival. Se añade condición local/visitante. Las dos partes deben aportar exposición positiva, 20 pases con geometría y 20 eventos localizados como mínimo. Se agregan estas siete variables por exposición nominal del jugador, y se añaden cinco indicadores de liga. Son aproximaciones de oportunidades del partido completo, no posesión, presencia simultánea, fuerza de liga ni datos de seguimiento.

El KNN original y el residualizado comparten candidatos, métricas, escalas y pesos. Por posición, el contexto se estandariza solo en la ventana inicial, se limita a ±3 y se ajusta ridge con intercepto no penalizado y lambda fija 0,20 (error medio cuadrático + penalización). Se resta de las métricas estandarizadas la estimación contextual congelada, sin reescalar residuos ni reajustar con la ventana posterior. Distancia euclídea ponderada; se excluye la identidad de referencia y se conserva el perfil más próximo por identidad.

La tabla anterior muestra que la persistencia media de los cinco vecinos disminuye en defensa (−1,85 pp), centro del campo (−2,36 pp) y ataque (−4,71 pp). Los vecinos iniciales cambian de Sergio Ramos a R. Thomas para Hummels; de Thiago a Iniesta para Modrić; y de Rodrigo a Gerard Moreno para Firmino. Rodrigo pasa al cuarto puesto posterior en el modelo original; Gerard Moreno al 65 en el ajustado. No demuestra equivalencia futbolística.

**Decisión:** conservar el modelo original y utilizar el ajuste contextual para estudiar la sensibilidad de los candidatos. No se afirma que la estabilidad equivalga a calidad deportiva. No hay etiquetas de scouts independientes ni revisión de vídeo completada. La siguiente prueba debe usar datos independientes, evitando retocar el modelo sobre la misma ventana ya observada.

## Reproduction / Reproducción

From repository root, with the original pinned Wyscout source files available locally (see Phase 7):
```bash
pip install -r requirements-phase4.txt
python -m pse.league_context
python -m pse.league_context_publish
python -m unittest discover -s tests -p test_context.py -v
node tests/test_context.js
```

The audit records source hashes, exclusions, frozen coefficients and metrics. The public explorer includes only derived profile data.
