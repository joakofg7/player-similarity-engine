# Player Similarity Engine · Lab 09

Proyecto personal de Football Intelligence para explorar jugadores con estilos estadísticos similares. **Fases 1 y 2 completadas y ejecutadas: capa de datos auditable y representación estadística por rol.** Todavía no hay modelo KNN, clustering, PCA ni interfaz interactiva.

[English](README.md) · [Metodología técnica](docs/methodology.md) · [Auditoría real](snapshot/quality_report.json) · [Pruebas](snapshot/test_results.txt)

![StatsBomb source attribution](assets/statsbomb-logo-compact.png)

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

23/23 controles específicos y 28/28 pruebas acumuladas superadas. Se conservan por separado los indicadores de rendimiento (goles, xG, porcentajes de acierto y pérdidas); 217 porcentajes de regate siguen ausentes, sin imputación. Los datos son históricos y contextuales; las acciones completadas también reflejan ejecución. No existe aún un ranking de similitud validado.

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

Las 27 columnas candidatas contienen tasas por 90 minutos y porcentajes con denominador observado. Para acceder a la futura búsqueda se requieren 270 minutos en el mismo rol, tres partidos con exposición en dicho rol y una cohorte conjunta de al menos diez perfiles. No es una regla de calidad deportiva. Los mediapuntas (9 perfiles elegibles por exposición) y porteros quedan fuera del primer modelo; se conservan sus registros privados. La edad y otros datos biográficos no vienen de esta fuente y no se inventan.

## Ejecutar

Reutiliza las cachés verificadas del proyecto [Football Data Platform](https://github.com/joakofg7/football-data-platform). Desde la raíz de Player Similarity Engine, indicando las rutas de tus cachés:

```bash
python -m pse.build --world-cup ../football-data-platform/data/raw/world-cup --euro ../football-data-platform/data/raw/euro-2024
python -m unittest discover -s tests -v
```

Las instrucciones completas, incluida la prueba con cachés reales, están en [README.md](README.md). Python 3.11+; sin dependencias externas para esta fase. Los CSV y los datos originales permanecen en local. El código y la evidencia agregada se publican en GitHub.

## Próxima fase

Construir la búsqueda por vecinos próximos con distancia ponderada dentro del mismo rol, excluir todos los perfiles del jugador de referencia y explicar las contribuciones de cada variable. Después se abordarán clustering, PCA y validación de estabilidad. El sistema será experimental, no una recomendación automática de fichaje.

Fuente: [StatsBomb Open Data](https://github.com/hudl/open-data). No hay conexión ni afiliación con clubes o proveedores. La licencia MIT se aplica al código propio; los datos y marcas de terceros conservan sus condiciones.
