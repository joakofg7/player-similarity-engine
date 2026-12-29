"""Phase 9: fixed-match event evidence for the forward scouting case (no video labels)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import zipfile

from .league import LEAGUES, acquire, decode_archive, exposure, location
from .league_casebook import fixture_catalog
from .league_casebook_publish import clock
from .league_dashboard import safe_json

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["id", "half", "second_in_half", "event_type", "subevent_type", "x", "y", "end_x", "end_y", "tags"]
OBSERVED = {1, 7, 8, 10}
FORWARD_ID = 15808
PILOT_ID = 70129
CASE = "link_forward"

def event_row(e):
    """Keep only the model's involvement categories and valid regulation clock."""
    t = clock(e)
    typ = int(e["eventId"])
    if t is None or typ not in OBSERVED:
        return None
    tags = sorted({int(x["id"]) for x in e["tags"]})
    pos = e["positions"]
    origin = pos[0] if pos and location(pos[0]) else None
    dest = pos[1] if typ == 8 and origin and len(pos) >= 2 and location(pos[1]) else None
    sub = e["subEventId"]
    return [
        int(e["id"]), 1 if e["matchPeriod"] == "1H" else 2, float(e["eventSec"]),
        typ, int(sub) if str(sub).isdigit() else None,
        origin["x"] if origin else None, origin["y"] if origin else None,
        dest["x"] if dest else None, dest["y"] if dest else None, tags
    ]

def metrics(rows, minutes):
    def passes(r): return r[3] == 8
    pos = [r for r in rows if r[5] is not None]
    pass_rows = [r for r in rows if passes(r)]
    tagged = [r for r in pass_rows if (1801 in r[9]) != (1802 in r[9])]
    geometry = [r for r in pass_rows if r[7] is not None]
    out = {
        "minutes": minutes, "events": len(rows), "positions": len(pos),
        "passes": len(pass_rows), "passes_tagged_unambiguously": len(tagged),
        "passes_accurate": sum(1801 in r[9] for r in tagged),
        "pass_geometry": len(geometry),
        "progressive_passes": sum(r[7]-r[5] >= 10 for r in geometry),
        "passes_from_own_half": sum(r[5] < 50 for r in pass_rows if r[5] is not None),
        "pass_origins": sum(r[5] is not None for r in pass_rows),
        "key_or_assist_passes": sum(bool({301,302}&set(r[9])) for r in pass_rows),
        "nonpenalty_shots": sum(r[3] == 10 for r in rows),
        "shot_goals": sum(r[3] == 10 and 101 in r[9] for r in rows),
        "aerial_duels": sum(r[3] == 1 and r[4] == 10 for r in rows),
        "wide_events": sum(r[6] <= 20 or r[6] >= 80 for r in pos),
        "x_sum": sum(r[5] for r in pos),
    }
    return out

def collect(casebook, raw):
    raw=Path(raw)
    manifest=acquire(raw)
    case=next(c for c in casebook["cases"] if c["brief"]==CASE)
    assert case["reference"]["id"]==FORWARD_ID and case["review_status"]=="pending"
    source_profiles=[case["reference"], *sorted([*case["candidates"],case["control"]],key=lambda p:p["name"].casefold())]
    assert len(source_profiles)==7 and PILOT_ID in [p["id"] for p in source_profiles]
    catalog=fixture_catalog(raw)
    requests={};by_league=defaultdict(set);profiles=[];source_counts=defaultdict(Counter)
    for p in source_profiles:
        profile={k:p[k] for k in ("league","id","teamId","name","fullName","team")}
        profile["matches"]=[]
        assert len(p["review_fixtures"])==2 and {f["side"] for f in p["review_fixtures"]}=={"home","away"}
        for f in p["review_fixtures"]:
            m=catalog[f["matchId"]]
            assert m["date"] >= casebook["cutoff_utc"] and m["league"]==p["league"]
            team=m["teams"][str(p["teamId"])]
            assert team["side"]==f["side"]
            a,b=exposure(team["formation"])[p["id"]]
            assert b-a==f["minutes"] and b-a>=60
            key=f["matchId"],p["teamId"],p["id"]
            assert key not in requests
            match={k:f[k] for k in ("matchId","date","fixture","side","minutes")}
            match.update({"start":a,"end":b,"events":[]})
            profile["matches"].append(match)
            requests[key]=match
            by_league[p["league"]].add(key)
        profiles.append(profile)
    ids=set()
    with zipfile.ZipFile(raw/"events.zip") as z:
        for league,keys in sorted(by_league.items()):
            for e in decode_archive(z,"events",LEAGUES[league][0]):
                key=tuple(int(e[k]) for k in ("matchId","teamId","playerId"))
                if key not in keys: continue
                m=requests[key];c=source_counts[key];c["source"]+=1
                t=clock(e)
                if t is None:
                    c["out_of_regulation"]+=1
                    continue
                if t/60 < m["start"]-1 or t/60 > m["end"]+1:
                    c["outside_nominal_interval"]+=1
                    continue
                row=event_row(e)
                if row is None:
                    c["other_event_types"]+=1
                    continue
                if row[0] in ids: raise ValueError("duplicate event ID")
                ids.add(row[0]);c["included"]+=1;m["events"].append(row)
    for key,m in requests.items():
        m["events"].sort(key=lambda r:(r[1],r[2],r[0]))
        counts=source_counts[key]
        if counts["source"]!=sum(counts[k] for k in ("out_of_regulation","outside_nominal_interval","other_event_types","included")):
            raise ValueError("unreconciled source rows")
        if counts["included"]!=len(m["events"]):raise ValueError("unreconciled included events")
        m["accounting"]={k:counts[k] for k in ("source","out_of_regulation","outside_nominal_interval","other_event_types","included")}
        m["metrics"]=metrics(m["events"],m["minutes"])
    sources=json.loads((ROOT/"web/casebook_sources.json").read_text())["fixture_links"]
    known={str(m["matchId"]) for p in profiles for m in p["matches"]}
    links={k:v for k,v in sources.items() if k in known}
    # The official City full replay is listed publicly, but requires CITY+.
    links.setdefault("2499943",[]).append({"kind":"subscription","publisher":"Manchester City · CITY+","url":"https://www.mancity.com/citytv/city-plus/liverpool-v-city-premier-league-2017-18-full-match-replay-63723679"})
    return {
        "version":"0.9.0", "case":CASE, "status":"event_evidence_only",
        "video_reviews_completed":0, "independent_scout_labels":0,
        "dataset_doi":casebook["dataset_doi"],"paper_doi":casebook["paper_doi"],"licence":casebook["licence"],
        "fields":FIELDS, "reference_id":FORWARD_ID, "pilot_candidate_id":PILOT_ID,
        "profiles":profiles, "fixture_links":links,
        "source_manifest":manifest,
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",type=Path,default=Path("data/wyscout/raw"))
    parser.add_argument("--input",type=Path,default=Path("output/phase8/casebook.json"))
    parser.add_argument("--dest",type=Path,default=Path("docs"))
    parser.add_argument("--audit",type=Path,default=Path("snapshot/phase9/event_review_audit.json"))
    a=parser.parse_args()
    data=collect(json.loads(a.input.read_text()),a.raw)
    template=(ROOT/"web/event_review.html").read_text()
    assert template.count("__EVENT_REVIEW_DATA__")==1
    # Public data are a compact, filtered open-data excerpt; not complete source files.
    public={k:v for k,v in data.items() if k!="source_manifest"}
    html=template.replace("__EVENT_REVIEW_DATA__",safe_json(public))
    a.dest.mkdir(parents=True,exist_ok=True)
    (a.dest/"event-review.html").write_text(html,encoding="utf-8")
    ledger=[]
    for p in data["profiles"]:
        for m in p["matches"]:
            ledger.append({**{k:p[k] for k in ("id","name","team")},**{k:m[k] for k in ("matchId","side","fixture","date","minutes","accounting","metrics")}})
    n=sum(m["accounting"]["included"] for m in ledger)
    audit={
        "status":"PASS", "version":data["version"],
        "source_manifest":data["source_manifest"],
        "phase8_input_sha256":hashlib.sha256(a.input.read_bytes()).hexdigest(),
        "selection":"Phase 8 frozen forward case, fixed earliest qualifying home/away matches; no ranking refit",
        "profiles":len(data["profiles"]), "player_fixture_records":len(ledger), "distinct_fixtures":len({m["matchId"] for m in ledger}),
        "included_events":n, "source_events_for_selected_profiles":sum(m["accounting"]["source"] for m in ledger),
        "source_accounting":dict(sum((Counter(m["accounting"]) for m in ledger),Counter())),
        "video_reviews_completed":0, "independent_scout_labels":0,
        "metrics":ledger, "event_review_html_sha256":hashlib.sha256(html.encode()).hexdigest()
    }
    a.audit.parent.mkdir(parents=True,exist_ok=True)
    a.audit.write_text(json.dumps(audit,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(f"Published {n} event rows across {len(ledger)} player-fixture records; video pending.")
if __name__=="__main__":
    main()
