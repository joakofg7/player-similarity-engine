"""Generate an offline, private PCA exploration preview; never publish profile contents."""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .source import REVISION, digest


def render(phase4,output):
    phase4=Path(phase4)
    report=json.loads((phase4/"archetype_audit.json").read_text(encoding="utf-8"))
    if report["status"]!="PASS" or report["source_revision"]!=REVISION:
        raise ValueError("Phase 4 computational gate or revision mismatch")
    for filename in ("role_models.json","profile_projection.csv"):
        if digest(phase4/filename)!=report["private_artifact_hashes"][filename]:
            raise ValueError(f"Phase 4 hash mismatch: {filename}")
    with (phase4/"profile_projection.csv").open(newline="",encoding="utf-8") as f:
        rows=list(csv.DictReader(f))
    for row in rows:
        for field in ("pc1","pc2","minutes"):
            row[field]=float(row[field])
            if not math.isfinite(row[field]):
                raise ValueError("Nonfinite projection")
        row["cluster"]=int(row["cluster"]) if row["cluster"] else None
        row["heldout_assignment_agreement"]=float(row["heldout_assignment_agreement"]) if row["heldout_assignment_agreement"] else None
    if len(rows)!=report["profiles"] or set(r["role"] for r in rows)!=set(report["roles"]):
        raise ValueError("Projection population mismatch")
    roles={role:{"variance":r["pca"]["variance_2d"],"recall":r["pca"]["distinct_top5_recall_mean"],
                 "variance_ratio":r["pca"]["variance_ratio"],
                 "status":r["cluster_status"],"k":r["selected_k"]} for role,r in report["roles"].items()}
    # Escape script delimiters even if provider metadata contains markup.
    payload=json.dumps({"roles":roles,"profiles":rows},ensure_ascii=False,allow_nan=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    template=Path(__file__).with_name("pca_preview.html").read_text(encoding="utf-8")
    if template.count("__PSE_DATA__")!=1:
        raise ValueError("Invalid preview template")
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(template.replace("__PSE_DATA__",payload),encoding="utf-8")
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase4",type=Path,default=Path("output/phase4"))
    parser.add_argument("--out",type=Path,default=Path("output/phase4/pca_explorer.html"))
    args=parser.parse_args()
    print(render(args.phase4,args.out))


if __name__=="__main__":
    main()
