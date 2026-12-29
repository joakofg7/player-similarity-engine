"""Publish the frozen context comparison as a verified, bilingual static experiment."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
from .league import LEAGUES
from .league_context import CONTEXT_FIELDS
from .league_dashboard import safe_json

ROOT=Path(__file__).resolve().parents[1]
def sha(s): return hashlib.sha256(s.encode("utf-8")).hexdigest()
def pack(p):
    def window(w):
        return [w[k] for k in ("minutes","matches","context","baseline","adjusted","raw")] if w else None
    return [p[k] for k in ("league","teamId","id","role","name","fullName","team")]+[window(p["opening"]),window(p["holdout"])]

def verify(payload,audit):
    if audit["status"]!="PASS" or payload["version"]!=audit["version"] or payload["cutoff_utc"]!=audit["cutoff_utc"]:raise ValueError("context lineage")
    if payload["dataset_doi"]!=audit["dataset_doi"] or payload["context_fields"]!=list(CONTEXT_FIELDS):raise ValueError("context schema")
    rows=payload["profiles"];keys={(p["league"],p["teamId"],p["id"],p["role"]) for p in rows}
    if len(keys)!=len(rows) or len(rows)!=audit["profiles"]:raise ValueError("profile identity")
    if sum(p["holdout"] is not None for p in rows)!=audit["common_profiles"]:raise ValueError("holdout coverage")
    for p in rows:
        fs=payload["roles"][p["role"]]["features"]
        if not math.isclose(sum(f["weight"] for f in fs),1):raise ValueError("weight normalization")
        if p["league"] not in LEAGUES:raise ValueError("league")
        for w in (p["opening"],p["holdout"]):
            if w is None:continue
            if w["minutes"]<450 or w["matches"]<5:raise ValueError("exposure gate")
            if len(w["context"])!=7 or not all(len(w[k])==len(fs) for k in ("baseline","adjusted","raw")):raise ValueError("vector shape")
            if not all(math.isfinite(z) for k in ("context","baseline","adjusted","raw") for z in w[k]):raise ValueError("nonfinite")
    for r in ("DEF","MID","FWD"):
        x=payload["roles"][r];y=audit["roles"][r]
        if x!= {k:v for k,v in y.items() if k!="context_model"}:raise ValueError("role metadata differs")
        cohort=[p for p in rows if p["role"]==r]
        if len(cohort)!=x["opening_profiles"] or sum(p["holdout"] is not None for p in cohort)!=x["common_profiles"]:raise ValueError("role count")
    if payload["cases"]!=audit["cases"] or payload["video_reviews_completed"]!=0 or payload["independent_scout_labels"]!=0:raise ValueError("case status")

def render(payload,audit,dest):
    verify(payload,audit)
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    data_dir=dest/"context-data";data_dir.mkdir(exist_ok=True)
    chunks=[];active=[];size=0
    for p in payload["profiles"]:
        row=pack(p);n=len(safe_json(row).encode())+1
        if active and size+n>85000:chunks.append(active);active=[];size=0
        active.append(row);size+=n
    if active:chunks.append(active)
    assets=[];scripts=[]
    for i,c in enumerate(chunks,1):
        content="window.PSE_CONTEXT_ROWS=(window.PSE_CONTEXT_ROWS||[]).concat("+safe_json(c)+");\n"
        digest=sha(content);name=f"context-v010-{i:02d}-{digest[:10]}.js"
        (data_dir/name).write_text(content,encoding="utf-8")
        assets.append({"path":"docs/context-data/"+name,"sha256":digest,"profiles":len(c)})
        scripts.append(f'<script src="context-data/{name}"></script>')
    meta={k:v for k,v in payload.items() if k!="profiles"}|{"expected_profiles":len(payload["profiles"]),"common_profiles":audit["common_profiles"]}
    t=(ROOT/"web/context.html").read_text();assert t.count("__CONTEXT_METADATA__")==1 and t.count("<!-- __CONTEXT_ASSETS__ -->")==1
    html=t.replace("__CONTEXT_METADATA__",safe_json(meta)).replace("<!-- __CONTEXT_ASSETS__ -->","\n".join(scripts))
    (dest/"context.html").write_text(html,encoding="utf-8")
    manifest={"version":audit["version"],"dataset_doi":audit["dataset_doi"],"licence":audit["licence"],"profiles":audit["profiles"],"common_profiles":audit["common_profiles"],"html_sha256":sha(html),"assets":assets}
    (data_dir/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    audit["publication"]=manifest
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--payload",type=Path,default=Path("output/phase10/context_payload.json"));p.add_argument("--audit",type=Path,default=Path("output/phase10/context_audit.json"));p.add_argument("--dest",type=Path,default=Path("docs"));p.add_argument("--snapshot",type=Path,default=Path("snapshot/phase10/context_audit.json"))
    a=p.parse_args();result=render(json.loads(a.payload.read_text()),json.loads(a.audit.read_text()),a.dest)
    a.snapshot.parent.mkdir(parents=True,exist_ok=True);a.snapshot.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print("Published",result["profiles"],"profiles in",len(result["publication"]["assets"]),"verified assets")
if __name__=="__main__":main()
