# Player Similarity Engine · Lab 09

Proyecto personal de Football Intelligence para explorar jugadores con estilos estadísticos similares. **Fase 11: prueba independiente club-selección, con liga 2017/18 y torneos internacionales.** Se conserva la demo ficticia y se mantienen en privado los perfiles individuales de StatsBomb. Queda pendiente la revisión cualitativa mediante vídeo.

[English](README.md) · [Metodología técnica](docs/methodology.md) · [Auditoría real](snapshot/quality_report.json) · [Pruebas](snapshot/test_results.txt)

![StatsBomb source attribution](assets/statsbomb-logo-compact.png)

## Fase 11 — Validación independiente

[Abrir explorador](https://joakofg7.github.io/player-similarity-engine/transfer.html?lang=es) · [Metodología](docs/transfer_methodology.md) · [Auditoría](snapshot/phase11/transfer_audit.json) · [Pruebas](snapshot/phase11/test_results.txt)

Sin reajuste: se transfiere el modelo congelado de fase 10 a los partidos Wyscout del Mundial 2018 (posterior) y la Eurocopa 2016 (retrospectiva). En la variante contextual se neutralizan liga y localía nominal en ambas muestras con medias de entrenamiento. Mundial: 109 identidades comunes; persistencia de cinco vecinos original 27,71% vs contexto neutral 24,95%; recuperación de la propia identidad en top 5 48,62% vs 38,53%. Eurocopa: 80, 31,75% vs 29,00% y 51,25% vs 42,50%. El original sigue como referencia. No sustituye una segunda temporada de liga ni verifica similitud por vídeo.

## Fase 10 — Similitud con ajuste contextual

[Abrir experimento](https://joakofg7.github.io/player-similarity-engine/context.html?lang=es) · [Metodología y resultados](docs/context_methodology.md) · [Auditoría](snapshot/phase10/context_audit.json) · [Pruebas](snapshot/phase10/test_results.txt)

Comparación sobre la misma cohorte del modelo original y un ajuste ridge por posición, que residualiza las métricas respecto al contexto de eventos de compañeros, rivales y liga. Ajuste con 1.412 perfiles de la primera ventana y evaluación congelada sobre 1.119 perfiles comunes. El solapamiento medio de los cinco vecinos disminuye de 7,22% a 5,37% (DEF), 10,41% a 8,05% (MID) y 16,00% a 11,29% (FWD). Se conserva el modelo original como referencia; el ajuste es un diagnóstico experimental, no una mejora validada. Revisión de vídeo pendiente.

## Fase 9 — Event Review

[Explorador de eventos bilingüe](https://joakofg7.github.io/player-similarity-engine/event-review.html?lang=es) · [Resultados del piloto y metodología](docs/event_review_methodology.md) · [Auditoría](snapshot/phase9/event_review_audit.json) · [Pruebas](snapshot/phase9/test_results.txt)

El caso de delantero asociativo incorpora 777 acciones admisibles de 14 registros jugador-partido (7 perfiles, 13 partidos distintos). Compara a Firmino con los seis perfiles, filtra por local/visitante y tipo de acción, consulta mapas y el registro cronológico, destaca un evento y exporta evidencia trazable. En los cuatro partidos del piloto, Firmino registra 34,50 pases/90 y 8,00 duelos aéreos/90 frente a 28,95 y 2,11 de Rodrigo, que tiene más tiros sin penalti (3,16 frente a 2,00 por 90). Son diferencias descriptivas de muestra, no una confirmación táctica ni un nuevo ranking. La validación mediante vídeo sigue pendiente.

## Fase 8 — Scouting Casebook

[Cuaderno interactivo bilingüe](https://joakofg7.github.io/player-similarity-engine/cases.html?lang=es) · [Protocolo temporal](docs/casebook_methodology.md) · [Auditoría](snapshot/phase8/casebook_audit.json) · [Pruebas](snapshot/phase8/test_results.txt)

Corte cronológico el 1 de enero de 2018. Ajuste únicamente en la primera ventana (1.415 perfiles), con 1.124 perfiles jugador-club comparables en ambas. Solapamiento medio de los cinco vecinos en el conjunto común: 7,12% DEF, 10,36% MID y 15,75% FWD, frente a azar teórico de 1,09%, 1,14% y 2,22%. El resultado muestra inestabilidad y no es una validación deportiva. Los casos Hummels, Modrić y Firmino incluyen ranking inicial, contraste temporal, candidato de rango mediano, partidos sugeridos, 108 pistas de reloj de evento y ficha local de revisión sin conocer el ranking. Aún no se han emitido valoraciones de vídeo.

## Fase 7 — datos reales de ligas europeas

[Dashboard real](https://joakofg7.github.io/player-similarity-engine/) · [Demo ficticia histórica](https://joakofg7.github.io/player-similarity-engine/demo.html) · [Metodología](docs/league_methodology.md) · [Auditoría](snapshot/phase7/league_audit.json) · [Atribución y licencia](docs/league-data/NOTICE.md)

Wyscout/Pappalardo y Massucco (2019), bajo CC BY 4.0: 1.826 partidos de liga, 3.071.395 eventos de origen y 1.499 perfiles elegibles (1.492 identidades distintas). La posición principal del catálogo se agrupa en defensa, centrocampista y delantero. No se mezcla con StatsBomb ni se infieren roles tácticos. Se excluyen nueve registros equipo-partido por cadenas de sustituciones ausentes o inválidas. Resultados históricos, no recomendaciones de mercado actuales.

```bash
pip install -r requirements-phase4.txt
python -m pse.league --download
python -m pse.league_dashboard
python -m unittest discover -s tests -p test_league.py -v
```

## Fase 6 — aplicación interactiva

[Demo ficticia histórica](https://joakofg7.github.io/player-similarity-engine/demo.html) · [Documentación del dashboard](docs/dashboard.md) · [Pruebas](snapshot/phase6/test_results.txt)

Buscador por rol, filtros de candidatos, ranking exacto, comparación por variables, mapa PCA, evidencia de estabilidad y exportación CSV. La demo pública contiene 108 perfiles **ficticios**, simulados independientemente; la edición histórica local utiliza 305 perfiles elegibles y verifica los artefactos de las fases 4 y 5.

```bash
pip install -r requirements-phase4.txt
python -m pse.dashboard --mode demo
python -m pse.dashboard --mode private
node tests/test_dashboard.js docs/demo.html
```

Para GitHub Pages selecciona la rama `main` y la carpeta `/docs`. No publiques el HTML histórico ni las exportaciones individuales.

## Fase 5 — robustez histórica y revisión de casos

[Metodología](docs/validation.md) · [Auditoría agregada](snapshot/phase5/validation_audit.json) · [Pruebas](snapshot/phase5/test_results.txt)

Se reconstruyen perfiles al omitir partidos a partir de los eventos y exposición originales, manteniendo el escalado del modelo. Se evalúan cambios de pesos, eliminación de bloques y perturbaciones simultáneas de consulta y candidatos, comparando poblaciones idénticas. En una prueba separada se ajustan variables y escalado exclusivamente en el torneo de referencia para buscar la misma identidad en el otro torneo, dentro del mismo rol.

| Experimento | Coincidencia/recuperación top 5 |
|---|---:|
| Omitir partido de consulta (1.305 válidos de 1.324) | 69,1% |
| Subconjunto estricto de 270 min y 3 partidos (831 omisiones) | 76,8% |
| Omisiones bilaterales (5.973 consultas-ensayo evaluadas) | 54,9% |
| Variar peso de bloque ±50% (2.714 escenarios) | 89,3% |
| Eliminar bloque de variables (1.357 escenarios) | 66,4% |
| Recuperación de misma identidad entre torneos (58 consultas direccionales, 29 identidades) | 32,8% (referencia uniforme 16,6%) |

Los resultados no son medidas de acierto futbolístico ni probabilidades. El ranking no es perfectamente estable y debe interpretarse como lista de candidatos. Superadas las 19/19 comprobaciones computacionales y las 57/57 pruebas automatizadas acumuladas. Los casos individuales contienen evidencia y una ficha para revisión humana de vídeo, todavía pendiente.

```bash
python -m pse.validation --phase1 output/phase1 --phase2 output/phase2 --out output/phase5
python -m pse.case_review --case PLAYER_ID:TOURNAMENT:ROLE
```

Se publican exclusivamente código y auditorías agregadas; los perfiles individuales y casos son privados.

## Fase 4 — PCA y análisis de arquetipos

[Metodología](docs/archetypes_pca.md) · [Auditoría agregada](snapshot/phase4/archetype_audit.json) · [Pruebas](snapshot/phase4/test_results.txt)

Se aplica PCA por rol sobre la misma geometría ponderada que KNN; los filtros del explorador local bilingüe no recalculan los ejes. Se someten 20 propuestas K-means (k=2 a 5, cinco roles) a criterios de tamaño, separación (silhouette >=0,25) y estabilidad mediante 30 submuestras agrupadas por identidad. Los 16 centrocampistas CM no alcanzan el mínimo de 25 identidades para intentar clustering.

**81/81 comprobaciones computacionales y 49/49 pruebas automatizadas acumuladas superadas. Ninguna propuesta supera todos los criterios de aceptación.** No se asignan arquetipos a los jugadores. No se han reducido los umbrales a posteriori.

| Rol | Varianza explicada en 2D | Recuperación media top 5 en 2D |
|---|---:|---:|
| CB | 58,8% | 35,8% |
| FB | 58,7% | 42,4% |
| DM | 55,2% | 43,5% |
| CM | 88,6% | 88,8% |
| W | 63,6% | 61,3% |
| ST | 61,0% | 64,0% |

No representan exactitud predictiva. El ranking sigue usando todas las dimensiones.

```bash
python -m pip install -r requirements-phase4.txt
python -m pse.archetypes --phase2 output/phase2 --out output/phase4
python -m pse.pca_view --phase4 output/phase4 --out output/phase4/pca_explorer.html
```

Abre el HTML generado en local. Las proyecciones individuales, los modelos ajustados y la vista permanecen privados.

## Fase 3 — motor de similitud explicable

[Metodología](docs/similarity_engine.md) · [Auditoría de recuperación](snapshot/phase3/retrieval_audit.json) · [Pruebas](snapshot/phase3/test_results.txt)

Búsqueda exacta de vecinos por distancia euclídea ponderada, dentro del mismo rol. Se excluyen todos los perfiles del jugador consultado y por defecto se conserva el mejor perfil elegible de cada jugador candidato. Los filtros de torneo, selección y minutos se aplican antes del ranking. Cada resultado desglosa las contribuciones de variables y bloques, valores originales y normalizados, recortes y contexto de rendimiento separado.

La puntuación representa el percentil empírico de cercanía respecto a pares de perfiles de jugadores distintos del rol completo. No cambia al filtrar y **no es una probabilidad ni una medida de talento**. Los 19/19 controles pasan sobre 305 consultas y 20.794 pares dirigidos de candidatos; también pasan las 39/39 pruebas automatizadas acumuladas con datos reales; todas las consultas tienen al menos cinco candidatos distintos sin filtros adicionales. Se comprueba el cálculo, no la calidad futbolística de las recomendaciones.

```bash
python -m pse.similarity --phase2 output/phase2 find --role DM --tournament euro-2024
python -m pse.similarity --phase2 output/phase2 neighbors --player-id PLAYER_ID --role DM --tournament euro-2024 --k 5
python -m pse.retrieval_audit --phase2 output/phase2 --out output/phase3
```

Sustituye PLAYER_ID por un ID elegible obtenido de la búsqueda. Los resultados individuales permanecen en local.

## Fase 2 — preparación estadística

[Metodología](docs/feature_preparation.md) · [Auditoría agregada](snapshot/phase2/quality_report.json) · [Pruebas](snapshot/phase2/test_results.txt)

Se han conservado los 305 perfiles candidatos (272 jugadores distintos) y seleccionado 42 combinaciones rol-variable de 84 posibles, equivalentes a 16 métricas distintas. Se han descartado nueve por correlación (Spearman absoluta >=0,85) y otras 33 por prioridad/capacidad. Se ajustan escalas robustas por rol: logaritmo en tasas, límites percentiles 5 y 95, centrado por mediana y división por rango intercuartílico. Cada bloque de acciones retenido tiene el mismo peso total; los filtros posteriores no recalculan la referencia.

| Rol | Perfiles | Variables |
|---|---:|---:|
| Centrales (CB) | 106 | 8 |
| Laterales (FB) | 75 | 8 |
| Pivotes (DM) | 46 | 7 |
| Centrocampistas (CM) | 16 | 4 |
| Extremos (W) | 32 | 8 |
| Delanteros (ST) | 30 | 7 |

23/23 controles específicos y 28/28 pruebas acumuladas superadas. Se conservan por separado los indicadores de rendimiento (goles, xG, porcentajes de acierto y pérdidas); 217 porcentajes de regate siguen ausentes, sin imputación. Los datos son históricos y contextuales; las acciones completadas también reflejan ejecución. Esta fase prepara el ranking de la fase 3; la validación futbolística sigue pendiente.

```bash
python -m pse.prepare --phase1 output/phase1 --out output/phase2
```

Los vectores individuales siguen siendo privados; GitHub contiene únicamente código y evidencia agregada.

## Resultados

- Mundial 2022 y Eurocopa 2024: 115 partidos y 422.561 eventos fuente de StatsBomb Open Data, 234 archivos verificados.
- 291.056 eventos candidatos asignados a un intervalo de exposición y rol.
- 1.021 jugadores distintos (ID del proveedor); 1.932 perfiles jugador-torneo-selección-rol.
- 4.307 registros jugador-partido-selección-rol; 305 perfiles candidatos (272 jugadores distintos).
- 25/25 controles de calidad y 15/15 pruebas, incluida reconstrucción reproducible en dos ejecuciones.

Se han reconstruido minutos de exposición a partir de eventos cronológicos: once inicial, sustituciones, cambios tácticos, entradas y salidas temporales y expulsiones. El reloj incluye descuento y prórroga, no las tandas. No son minutos oficiales ni tiempo efectivo de balón en juego. Se detectaron 76 entradas de alineaciones con intervalos negativos o solapados; los intervalos fuente no se usan como exposición. Los 17 desacuerdos de duración superiores a tres segundos en segmentos válidos y las cinco discrepancias de composición táctica se registran en la auditoría.

Las 27 columnas candidatas contienen tasas por 90 minutos y porcentajes con denominador observado. Para acceder a la búsqueda se requieren 270 minutos en el mismo rol, tres partidos con exposición en dicho rol y una cohorte conjunta de al menos diez perfiles. No es una regla de calidad deportiva. Los mediapuntas (9 perfiles elegibles por exposición) y porteros quedan fuera del primer modelo; se conservan sus registros privados. La edad y otros datos biográficos no vienen de esta fuente y no se inventan.

## Ejecutar

Reutiliza las cachés verificadas del proyecto [Football Data Platform](https://github.com/joakofg7/football-data-platform). Desde la raíz de Player Similarity Engine, indicando las rutas de tus cachés:

```bash
python -m pse.build --world-cup ../football-data-platform/data/raw/world-cup --euro ../football-data-platform/data/raw/euro-2024
python -m unittest discover -s tests -v
```

Las instrucciones completas, incluida la prueba con cachés reales, están en [README.md](README.md). Python 3.11+; las fases 1–3 no necesitan dependencias externas. La fase 4 utiliza dependencias opcionales fijadas en `requirements-phase4.txt`. Los CSV y los datos originales permanecen en local. El código y la evidencia agregada se publican en GitHub.

## Próximos pasos

Validación cualitativa mediante vídeo de casos históricos, estudio del contexto de ligas y disponibilidad de otras temporadas con licencia compatible. El sistema es experimental, no una recomendación automática de fichaje.

Fuentes: [StatsBomb Open Data](https://github.com/hudl/open-data) (perfiles individuales privados) y [Wyscout / Pappalardo y Massucco](https://doi.org/10.6084/m9.figshare.c.4415000.v5) (perfiles derivados publicados con atribución CC BY 4.0). La licencia MIT se aplica al código propio. No hay afiliación ni respaldo de clubes o proveedores.
