"""Publish the frozen transfer audit with checksum-bound, derived data assets."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from .league_dashboard import safe_json
from .league_transfer import GATES, TOURNAMENTS, ROLE_NAMES, passes_gate, load_frozen

ROOT=Path(__file__).resolve().parents[1]
def sha(s):return hashlib.sha256(s.encode("utf-8")).hexdigest()
def render(payload,audit,dest):
    a,_,frozen_hash=load_frozen()
    if audit["status"]!="PASS" or not payload["no_refit"] or payload["frozen_phase10_sha256"]!=frozen_hash or audit["frozen_phase10_sha256"]!=frozen_hash:raise ValueError("frozen lineage")
    if payload["video_reviews_completed"]!=0 or payload["independent_scout_labels"]!=0 or payload["features"]!={r:a["roles"][r]["features"] for r in ROLE_NAMES}:raise ValueError("feature lineage")
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True);data=dest/"transfer-data";data.mkdir(exist_ok=True)
    metadata={k:v for k,v in payload.items() if k!="tournaments"}|{"tournaments":{}}
    assets=[];scripts=[]
    for t in TOURNAMENTS:
        v=payload["tournaments"][t];rows=v["profiles"]
        if len({r["id"] for r in rows})!=len(rows):raise ValueError("duplicate identity")
        for gate in GATES:
            for role in ROLE_NAMES:
                rec=v["results"][gate][role];n=sum(r["role"]==role and passes_gate(r["international"],gate) for r in rows)
                if n!=rec["n"] or rec!={k:x for k,x in audit["tournaments"][t]["results"][gate][role].items() if not k.endswith("_details")}:raise ValueError("cohort mismatch")
        chunks=[];active=[];size=0
        for r in rows:
            n=len(safe_json(r).encode())+1
            if active and size+n>85000:chunks.append(active);active=[];size=0
            active.append(r);size+=n
        if active:chunks.append(active)
        for i,c in enumerate(chunks,1):
            content="window.PSE_TRANSFER_ROWS=window.PSE_TRANSFER_ROWS||{};window.PSE_TRANSFER_ROWS["+json.dumps(t)+"]=(window.PSE_TRANSFER_ROWS["+json.dumps(t)+"]||[]).concat("+safe_json(c)+");\n"
            digest=sha(content);name=f"transfer-v011-{t}-{i:02d}-{digest[:10]}.js"
            (data/name).write_text(content,encoding="utf-8")
            assets.append({"path":"docs/transfer-data/"+name,"sha256":digest,"tournament":t,"profiles":len(c)})
            scripts.append(f'<script src="transfer-data/{name}"></script>')
        metadata["tournaments"][t]={k:x for k,x in v.items() if k!="profiles"}|{"expected_rows":len(rows)}
    template=(ROOT/"web/transfer.html").read_text()
    assert template.count("__TRANSFER_METADATA__")==1 and template.count("<!-- __TRANSFER_ASSETS__ -->")==1
    html=template.replace("__TRANSFER_METADATA__",safe_json(metadata)).replace("<!-- __TRANSFER_ASSETS__ -->","\n".join(scripts))
    (dest/"transfer.html").write_text(html,encoding="utf-8")
    manifest={"version":audit["version"],"dataset_doi":audit["dataset_doi"],"licence":audit["licence"],"frozen_phase10_sha256":frozen_hash,
              "html_sha256":sha(html),"assets":assets}
    (data/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    audit["publication"]=manifest
    return audit
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--payload",type=Path,default=Path("output/phase11/transfer_payload.json"));p.add_argument("--audit",type=Path,default=Path("output/phase11/transfer_audit.json"));p.add_argument("--dest",type=Path,default=Path("docs"));p.add_argument("--snapshot",type=Path,default=Path("snapshot/phase11/transfer_audit.json"));args=p.parse_args()
    result=render(json.loads(args.payload.read_text()),json.loads(args.audit.read_text()),args.dest)
    args.snapshot.parent.mkdir(parents=True,exist_ok=True);args.snapshot.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n")
    print("Published",sum(x["profiles"] for x in result["publication"]["assets"]),"tournament/identity records;",len(result["publication"]["assets"]),"assets")
if __name__=="__main__":main()
