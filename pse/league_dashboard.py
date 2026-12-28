"""Publish only the verified derived profile dataset and the bilingual static application."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import math

ROOT=Path(__file__).resolve().parents[1]
def safe_json(x):
    return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")

def checked_payload(payload,audit):
    if not (audit["status"]=="PASS" and payload["mode"]=="league"): raise ValueError("League publication integrity check failed")
    if not (payload["revision"]==audit["source_doi"] and payload["season"]==audit["season"]): raise ValueError("League publication integrity check failed")
    profiles=payload["profiles"];keys=[(p["t"],p["teamId"],p["id"],p["role"]) for p in profiles]
    if not (len(keys)==len(set(keys))==audit["profiles"]): raise ValueError("League publication integrity check failed")
    if not (len({p["id"] for p in profiles})==audit["unique_players"]): raise ValueError("League publication integrity check failed")
    if not (audit["matches"]==1826 and audit["events"]==3071395): raise ValueError("League publication integrity check failed")
    if not (set(payload["roles"])=={"DEF","MID","FWD"}): raise ValueError("League publication integrity check failed")
    if not (set(p["t"] for p in profiles)==set(audit["coverage"])): raise ValueError("League publication integrity check failed")
    if not (all(c["eligible_team_match_share"]>=.99 for c in audit["coverage"].values())): raise ValueError("League publication integrity check failed")
    if not (all(c.get("outside_nominal_interval_events",0)/c["source_events"]<.001 for c in audit["coverage"].values())): raise ValueError("League publication integrity check failed")
    for name,p in payload["roles"].items():
        fs=p["features"]
        if not (len(fs)>=3 and math.isclose(sum(x["weight"] for x in fs),1)): raise ValueError("Invalid feature weights")
        if not (0<p["variance"]<=1 and 0<=p["recall"]<=1 and len(p["axes"])==2): raise ValueError("League publication integrity check failed")
        cohort=[q for q in profiles if q["role"]==name]
        if not (len(cohort)==audit["roles"][name]["profiles"]): raise ValueError("League publication integrity check failed")
        identities={q["id"] for q in cohort}
        for q in cohort:
            if not (q["minutes"]>=900 and q["matches"]>=10 and len(q["raw"])==len(q["z"])==len(fs)): raise ValueError("League publication integrity check failed")
            if not (all(math.isfinite(x) for x in q["raw"]+q["z"]+q["pca"])): raise ValueError("League publication integrity check failed")
            if not (0<q["valid"]<=q["attempts"]==q["matches"]): raise ValueError("League publication integrity check failed")
            if not (all(0<=q[x]<=1 for x in ("overlap","joint","weight"))): raise ValueError("League publication integrity check failed")
            if not (all(int(k)!=q["id"] and int(k) in identities and 0<v<=q["valid"] for k,v in q["support"].items())): raise ValueError("League publication integrity check failed")
            if not (sum(q["support"].values())==5*q["valid"]): raise ValueError("League publication integrity check failed")
            if not (len(q["pca"])==2): raise ValueError("League publication integrity check failed")
    return True

def render(payload,audit,dest):
    checked_payload(payload,audit)
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    data_dir=dest/"league-data";data_dir.mkdir(exist_ok=True)
    # Split into hashed static JS assets to keep network payloads independently cacheable.
    # Dataset values are JSON literals, never interpolated into executable strings.
    chunks=[];active=[];size=0
    for p in payload["profiles"]:
        n=len(safe_json(p).encode("utf-8"))+1
        if active and size+n>85000:chunks.append(active);active=[];size=0
        active.append(p);size+=n
    if active:chunks.append(active)
    sources=[];assets=[]
    for i,chunk in enumerate(chunks,1):
        content="window.PSE_LEAGUE_PROFILES=(window.PSE_LEAGUE_PROFILES||[]).concat("+safe_json(chunk)+");\n"
        digest=hashlib.sha256(content.encode()).hexdigest()
        name=f"profiles-v070-{i:02d}-{digest[:10]}.js"
        (data_dir/name).write_text(content,encoding="utf-8")
        sources.append(f'<script src="league-data/{name}"></script>')
        assets.append({"path":"docs/league-data/"+name,"sha256":digest,"profiles":len(chunk)})
    metadata={k:v for k,v in payload.items() if k!="profiles"}|{"profiles":[],"expectedProfiles":len(payload["profiles"]),"externalProfiles":True}
    source=(ROOT/"web"/"template.html").read_text(encoding="utf-8")
    if not (source.count("__PSE_PAYLOAD__")==1): raise ValueError("League publication integrity check failed")
    source=source.replace("__PSE_PAYLOAD__",safe_json(metadata))
    source=source.replace('</script>\n<script>\n"use strict";','</script>\n'+"\n".join(sources)+'\n<script>\n"use strict";',1)
    if source.count("league-data/")!=len(chunks):raise ValueError("Missing data scripts")
    (dest/"index.html").write_text(source,encoding="utf-8")
    (dest/"league-data"/"manifest.json").write_text(json.dumps({"season":"2017/18","source_doi":payload["revision"],"licence":"CC BY 4.0","asset_files":assets,"index_sha256":hashlib.sha256(source.encode()).hexdigest()},indent=2)+"\n")
    print(f"{len(payload['profiles'])} profiles in {len(chunks)} verified assets")
    return assets

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--payload",type=Path,default=Path("output/phase7/league_payload.json"));p.add_argument("--audit",type=Path,default=Path("output/phase7/league_audit.json"));p.add_argument("--dest",type=Path,default=Path("docs"))
    a=p.parse_args();render(json.loads(a.payload.read_text()),json.loads(a.audit.read_text()),a.dest)
if __name__=="__main__":main()
