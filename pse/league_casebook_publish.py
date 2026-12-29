"""Publish the bilingual casebook with deterministic event-clock navigation cues."""
from __future__ import annotations
import argparse
from collections import defaultdict
from pathlib import Path
import json
import math
import zipfile
import hashlib

from .league import LEAGUES, acquire, decode_archive, exposure, location
from .league_casebook import fixture_catalog
from .league_dashboard import safe_json

ROOT=Path(__file__).resolve().parents[1]
CUE_TYPES={
    "DEF":["progression","aerial","defending"],
    "MID":["final_third","creation","defending"],
    "FWD":["creation","shot","take_on"],
}

def cue_classes(e, role):
    """Match only the same observable definitions as the league model."""
    typ=int(e["eventId"]);s=e["subEventId"];sub=int(s) if str(s).isdigit() else -1
    tags={int(t["id"]) for t in e["tags"]};ps=e["positions"];hits=[]
    if typ==8 and len(ps)>=2 and location(ps[0]) and location(ps[1]):
        if ps[1]["x"]-ps[0]["x"]>=10:hits.append("progression")
        if ps[0]["x"]<100/3*2<=ps[1]["x"]:hits.append("final_third")
    if typ==8 and tags&{301,302}:hits.append("creation")
    if typ==1 and sub==10:hits.append("aerial")
    if (typ==1 and sub==12) or 1401 in tags:hits.append("defending")
    if typ==10:hits.append("shot")
    if typ==1 and sub==11 and tags&{503,504}:hits.append("take_on")
    return [k for k in CUE_TYPES[role] if k in hits]

def clock(e):
    sec=e["eventSec"];p=e["matchPeriod"]
    if p not in ("1H","2H") or not isinstance(sec,(float,int)) or not math.isfinite(sec) or not 0<=sec<=2700:return None
    return (2700 if p=="2H" else 0)+sec

def collect_cues(audit,raw):
    catalog=fixture_catalog(raw);requests=defaultdict(list);by_league=defaultdict(set);all_fixtures=[]
    for c in audit["cases"]:
        for p in [c["reference"],*c["candidates"],c["control"]]:
            for f in p["review_fixtures"]:
                mid=f["matchId"];tid=p["teamId"];pid=p["id"]
                if catalog[mid]["league"]!=p["league"]:raise ValueError("fixture league mismatch")
                ex=exposure(catalog[mid]["teams"][str(tid)]["formation"])
                a,b=ex[pid]
                if b-a!=f["minutes"]:raise ValueError("fixture minute mismatch")
                key=(mid,tid,pid);requests[key].append((p["role"],a,b,f))
                by_league[p["league"]].add(key);all_fixtures.append(f)
    picked=defaultdict(dict)
    with zipfile.ZipFile(Path(raw)/"events.zip") as ez:
        for league,keys in by_league.items():
            country=LEAGUES[league][0]
            for e in decode_archive(ez,"events",country):
                key=tuple(int(e[x]) for x in ("matchId","teamId","playerId"))
                if key not in keys:continue
                role,a,b,_=requests[key][0];t=clock(e)
                if t is None or t/60<a-1 or t/60>b+1:continue
                for cls in cue_classes(e,role):
                    event=(t,int(e["id"]),cls)
                    if cls not in picked[key] or event<picked[key][cls]:picked[key][cls]=event
    n=0
    for key,reqs in requests.items():
        for role,a,b,f in reqs:
            f["cues"]=[{"second":int(t),"kind":cls} for t,_,cls in sorted(picked[key].values())]
            n+=len(f["cues"])
    return len(all_fixtures),n

def publish(audit,raw,dest):
    if audit["status"]!="PASS" or audit["matches_before"]+audit["matches_after"]!=1826:raise ValueError("invalid casebook audit")
    if any(c["review_status"]!="pending" or len(c["candidates"])!=5 for c in audit["cases"]):raise ValueError("invalid review case")
    acquire(raw)
    n,cues=collect_cues(audit,raw)
    sources=json.loads((ROOT/"web/casebook_sources.json").read_text())
    known={str(f["matchId"]) for c in audit["cases"] for p in [c["reference"],*c["candidates"],c["control"]] for f in p["review_fixtures"]}
    if not set(sources["fixture_links"])<=known:raise ValueError("source fixture not in review sample")
    audit["review_evidence"]={"player_fixture_records":n,"event_clock_cues":cues,"selection":"earliest qualifying recorded event of each predeclared type in each selected match; only observed ball events, no tracking, no video timestamps","external_sources":len(sources["fixture_links"]),"video_reviews_completed":0}
    audit["external_context"]=sources
    payload={k:audit[k] for k in ("version","dataset_doi","paper_doi","licence","cutoff_utc","matches_before","matches_after","roles","cases","review_evidence")}
    payload.update(sources);payload["leagues"]={"england":"Premier League 17/18","france":"Ligue 1 17/18","germany":"Bundesliga 17/18","italy":"Serie A 17/18","spain":"La Liga 17/18"}
    template=(ROOT/"web/casebook.html").read_text();assert template.count("__CASEBOOK_DATA__")==1
    html=template.replace("__CASEBOOK_DATA__",safe_json(payload))
    dest=Path(dest);dest.mkdir(exist_ok=True,parents=True)
    (dest/"cases.html").write_text(html,encoding="utf-8")
    audit["casebook_html_sha256"]=hashlib.sha256(html.encode()).hexdigest()
    print(f"Published {n} player-fixture review records, {cues} event-clock cues",flush=True)
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/wyscout/raw"))
    p.add_argument("--input",type=Path,default=Path("output/phase8/casebook.json"))
    p.add_argument("--dest",type=Path,default=Path("docs"))
    p.add_argument("--audit",type=Path,default=Path("snapshot/phase8/casebook_audit.json"))
    a=p.parse_args();audit=publish(json.loads(a.input.read_text()),a.raw,a.dest)
    a.audit.parent.mkdir(parents=True,exist_ok=True);a.audit.write_text(json.dumps(audit,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
if __name__=="__main__":main()
