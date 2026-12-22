# Player Similarity Engine · Lab 09

Proyecto personal de Football Intelligence para explorar jugadores con estilos estadísticos similares. **Fase 1 completada y ejecutada: construcción de la capa de datos auditable.** Todavía no hay modelo KNN, clustering, PCA ni interfaz interactiva.

[English](README.md) · [Metodología técnica](docs/methodology.md) · [Auditoría real](snapshot/quality_report.json) · [Pruebas](snapshot/test_results.txt)

![StatsBomb source attribution](assets/statsbomb-logo-compact.png)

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

Seleccionar métricas por rol, analizar correlaciones y nulos, normalizar distribuciones y separar estilo de rendimiento. Después se construirá la búsqueda por vecinos próximos, explicación de distancias, clustering y visualización PCA. El sistema será experimental, no una recomendación automática de fichaje.

Fuente: [StatsBomb Open Data](https://github.com/hudl/open-data). No hay conexión ni afiliación con clubes o proveedores. La licencia MIT se aplica al código propio; los datos y marcas de terceros conservan sus condiciones.
