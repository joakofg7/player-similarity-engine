"""Generate private Spanish statistical case dossiers and a qualitative review worksheet."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .similarity import SimilarityEngine
from .source import REVISION, digest
from .validation import profile_key


METRIC_ES={
 "open_passes_per90":"Pases en juego abierto/90","long_pass_share":"Proporción de pases largos",
 "long_passes_per90":"Pases largos/90","progressive_passes_per90":"Pases progresivos/90",
 "final_third_passes_per90":"Pases al último tercio/90","box_entry_passes_per90":"Pases al área/90",
 "progressive_carry_share":"Proporción de conducciones progresivas","progressive_carries_per90":"Conducciones progresivas/90",
 "carries_per90":"Conducciones/90","box_entry_carries_per90":"Conducciones al área/90",
 "dribbles_per90":"Regates intentados/90","recoveries_per90":"Recuperaciones/90","pressures_per90":"Presiones/90",
 "interceptions_per90":"Intercepciones/90","tackles_per90":"Entradas/90","blocks_per90":"Bloqueos/90",
 "clearances_per90":"Despejes/90","crosses_per90":"Centros/90","cross_share":"Proporción de centros",
 "shot_assists_per90":"Pases que conducen a tiro/90","nonpenalty_shots_per90":"Tiros sin penalti/90",
}


def perc(x):
    return "—" if x is None or x=="" else f"{100*float(x):.1f}%".replace(".",",")


def decimal(x):
    return f"{float(x):.2f}".replace(".",",")


def display_value(name,x):
    return perc(x) if name.endswith("_share") else decimal(x)


def md(value):
    return str(value).replace("|","\\|").replace("\n"," ")


def render(phase2,phase5,cases,out):
    engine=SimilarityEngine.load(Path(phase2))
    phase5=Path(phase5)
    audit=json.loads((phase5/"validation_audit.json").read_text(encoding="utf-8"))
    if audit["status"]!="PASS" or audit["source_revision"]!=REVISION or audit["phase2_artifact_hashes"]!=dict(engine.source_hashes):
        raise ValueError("Phase 5 gate/lineage mismatch")
    for name in ("profile_stability.csv","neighbor_omission_support.csv"):
        if digest(phase5/name)!=audit["private_artifact_hashes"][name]:
            raise ValueError("Phase 5 artifact hash mismatch")
    with (phase5/"profile_stability.csv").open(newline="",encoding="utf-8") as f:
        stability={profile_key(r):r for r in csv.DictReader(f)}
    with (phase5/"neighbor_omission_support.csv").open(newline="",encoding="utf-8") as f:
        support={(profile_key(r),int(r["candidate_player_id"])):r for r in csv.DictReader(f)}
    lines=["# Player Similarity Engine — revisión de casos",
           "", "**Lab 09 · Fase 5 · Dossier privado de análisis**",
           "", "Datos: StatsBomb Open Data (Mundial 2022 y Eurocopa 2024). Las comparaciones se basan en eventos registrados en el mismo rol. No constituyen una valoración de talento, una recomendación de fichaje ni un análisis de vídeo.",
           "", "## Cómo interpretar las pruebas",
           "", "- Coincidencia top 5: proporción media de las cinco identidades de la lista original que reaparecen tras una perturbación.",
           "- Retención por candidato: proporción de las omisiones válidas de un partido de la consulta en las que ese jugador permanece en el top 5, aunque pueda cambiar su perfil de torneo.",
           "- Sensibilidad bilateral: se omite un partido de cada perfil en cada ensayo; la comparación usa los mismos candidatos disponibles antes y después.",
           "- El percentil de cercanía representa posición en la distribución histórica de distancias, no un porcentaje de atributos idénticos.",
           ""]
    for num,case in enumerate(cases,1):
        try:pid,tournament,role=case.split(":")
        except ValueError as exc:raise ValueError("Case must use PLAYER_ID:TOURNAMENT:ROLE") from exc
        q=engine.resolve(int(pid),role,tournament)
        result=engine.neighbors(q,5)
        s=stability[q]
        lines.extend([f"## {num}. {md(result['query']['player'])} · {q.role} · {q.tournament}",
                      "", f"{md(result['query']['team'])} · {decimal(result['query']['minutes'])} minutos de exposición reconstruida en {result['query']['matches_with_role']} partidos",
                      "", "| Prueba | Resultado |","|---|---:|",
                      f"| Omisiones válidas (de intentadas) | {s['valid_omissions']}/{s['omission_attempts']} |",
                      f"| Omisiones que conservan 270 min y 3 partidos | {s['strict_eligible_omissions']} |",
                      f"| Coincidencia top 5 (consulta modificada) | {perc(s['lomo_top5_overlap'])} |",
                      f"| Coincidencia top 5 bilateral | {perc(s['joint_top5_overlap'])} |",
                      f"| Coincidencia top 5 al variar pesos ±50% | {perc(s['weight_top5_overlap'])} |",
                      f"| Coincidencia top 5 al suprimir un bloque | {perc(s['ablation_top5_overlap'])} |",
                      "", "### Lista original y retención tras omitir partidos",
                      "", "| # | Jugador y torneo | Percentil | Retención top 5 |","|---:|---|---:|---:|"])
        for n in result["neighbors"]:
            p=n["profile"];r=support[q,p["player_id"]]
            lines.append(f"| {n['rank']} | {md(p['player'])} · {md(p['team'])} · {p['tournament']} | {decimal(n['closeness_percentile'])} | {perc(r['top5_omission_support'])} |")
        closest=result["neighbors"][0]
        explanation=closest["explanation"]
        entries={x["feature"]:x for x in explanation["features"]}
        lines.extend(["",f"### Perfil más próximo: {md(closest['profile']['player'])}",
                      "", "Las siguientes diferencias se calculan sobre la escala original de cada métrica; el peso de la diferencia se obtiene en la escala robusta del motor.",
                      "", "| Métrica | Consulta | Candidato | Parte de la distancia² |","|---|---:|---:|---:|"])
        for name in dict.fromkeys(explanation["closest_features"]+explanation["largest_gap_features"]):
            e=entries[name]
            tag="Cercana" if name in explanation["closest_features"] else "Diferencia"
            if name in explanation["closest_features"] and name in explanation["largest_gap_features"]: # overlap possible in low-dimensional roles
                tag="Cercana y/o contributiva"
            if any(e[k] for k in ("query_clipped","candidate_clipped")):tag+="; recorte"
            lines.append(f"| {METRIC_ES.get(name,name)} ({tag}) | {display_value(name,e['query_raw'])} | {display_value(name,e['candidate_raw'])} | {decimal(e['difference_share_pct'])+'%' if e['difference_share_pct'] is not None else '—'} |")
        lines.extend(["","**Revisión de vídeo pendiente.** Contrastar la función en posesión y sin balón, el contexto del equipo y del rival, la altura y zona de las acciones, y las diferencias que el modelo detecta. No asumir equivalencia táctica por una distancia baja.",""])
    lines.extend(["## Ficha de validación cualitativa (pendiente de revisión humana)","",
                  "Para cada pareja: seleccionar al menos dos partidos completos por perfil; registrar competición, rival, fase de juego, rol observado y secuencias representativas. Revisar sin mirar primero el percentil para reducir sesgo de confirmación.","",
                  "| Criterio | Evidencia y observación |","|---|---|",
                  "| Rol y responsabilidades | Pendiente |","| Comportamiento con balón | Pendiente |","| Comportamiento sin balón | Pendiente |",
                  "| Contexto táctico y oposición | Pendiente |","| Diferencias relevantes no captadas por eventos | Pendiente |",
                  "| Evaluación de similitud (alta / media / baja / no concluyente) | Pendiente |","",
                  "No se ha revisado vídeo ni se ha utilizado información privada de ningún club. Estos casos se eligen como ilustración de la herramienta, no como una muestra representativa de precisión."])
    out=Path(out);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text("\n".join(lines)+"\n",encoding="utf-8")
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase2",type=Path,default=Path("output/phase2"))
    parser.add_argument("--phase5",type=Path,default=Path("output/phase5"))
    parser.add_argument("--case",action="append",required=True,help="PLAYER_ID:TOURNAMENT:ROLE")
    parser.add_argument("--out",type=Path,default=Path("output/phase5/case_review.md"))
    args=parser.parse_args()
    print(render(args.phase2,args.phase5,args.case,args.out))


if __name__=="__main__":
    main()
