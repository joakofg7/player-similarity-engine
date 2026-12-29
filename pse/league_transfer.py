"""Phase 11: independent match-domain transfer using the frozen Phase 10 fit.

No model is fitted here. International matches are from the same licensed source but
disjoint from the five training leagues. The 2018 World Cup is the forward test;
Euro 2016 is a backward-looking domain stress test, not forward validation.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import zipfile

from .league import (DOI,PAPER,LICENSE,LEAGUES,ROLES,COUNTS,acquire,keyed,decode_archive,
                     exposure,event_counts,combine,values,vector,ranking,np)
from .league_casebook import profile_metadata, fixture_catalog
from .league_context import CONTEXT_FIELDS,team_totals,match_context,predict
from .style import transformed

ROOT=Path(__file__).resolve().parents[1]
TOURNAMENTS={
    "world2018":("World_Cup",28,10078,64,101759,32,"2018-06-14","2018-07-15"),
    "euro2016":("European_Championship",102,9291,51,78140,24,"2016-06-10","2016-07-10"),
}
# Fixed before calculation. The primary international gate permits a three-match group stage.
GATES={"primary":(270,3),"strict":(450,5),"relaxed":(180,2)}
MODES=("baseline","context")
ROLE_NAMES=("DEF","MID","FWD")
K=5
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def pct(x):return round(float(x)*100,4)
def compact(x):return [round(float(z),10) for z in x]
def load_frozen(root=ROOT):
    root=Path(root)
    p=root/"snapshot/phase10/context_audit.json"
    a=json.loads(p.read_text());m=a["publication"]
    if a["status"]!="PASS" or a["version"]!="0.10.0" or a["dataset_doi"]!=DOI or a["video_reviews_completed"]!=0:raise ValueError("Phase 10 lineage")
    if json.loads((root/"docs/context-data/manifest.json").read_text())!=m:raise ValueError("manifest mismatch")
    rows=[]
    for f in m["assets"]:
        pth=root/f["path"]
        if sha(pth)!=f["sha256"]:raise ValueError("frozen profile hash")
        rows.extend(json.loads(pth.read_text().split(".concat(",1)[1].rsplit(");",1)[0]))
    if len(rows)!=a["profiles"] or len({tuple(r[:4]) for r in rows})!=len(rows):raise ValueError("frozen profile count")
    return a,rows,sha(p)
def club_reference(rows):
    # Choose the greatest nominal exposure in the league holdout; no tournament values.
    best={}
    for r in rows:
        if r[8] is None:continue
        id_=r[2]; old=best.get(id_)
        if old is not None and old[3]!=r[3]:raise ValueError("role mismatch")
        if old is None or (-r[8][0],-r[7][0],r[0],r[1])<(-old[8][0],-old[7][0],old[0],old[1]):best[id_]=r
    return best
def extract_target(raw, tournament, players, teams, league_ids, used_event_ids):
    name,comp,season,nmatches,nevents,nteam,start,end=TOURNAMENTS[tournament]
    with zipfile.ZipFile(raw/"matches.zip") as mz,zipfile.ZipFile(raw/"events.zip") as ez:
        ms=keyed(decode_archive(mz,"matches",name),"wyId");es=decode_archive(ez,"events",name)
    if len(ms)!=nmatches or len(es)!=nevents or set(ms)&league_ids:raise ValueError("tournament inventory")
    ledger={};all_exposure={};team_ids=set();ad=Counter();fixtures={}
    for mid,m in ms.items():
        if m["competitionId"]!=comp or m["seasonId"]!=season or m["status"]!="Played" or m["duration"] not in ("Regular","ExtraTime","Penalties") or len(m["teamsData"])!=2 or not start<=m["dateutc"][:10]<=end:raise ValueError("fixture identity")
        sides={int(k):v for k,v in m["teamsData"].items()}
        if {v["side"] for v in sides.values()}!={"home","away"}:raise ValueError("side identity")
        fixtures[mid]={"league":tournament,"teams":m["teamsData"],"date":m["dateutc"]}
        team_ids.update(sides)
        for tid,t in sides.items():
            if tid not in teams or t["teamId"]!=tid:raise ValueError("unknown team")
            ad["team_matches"]+=1
            try:ex=exposure(t["formation"])
            except (KeyError,ValueError,TypeError) as err:
                ad["excluded_team_matches"]+=1;ad["exclusion_"+str(err)]+=1;continue
            all_exposure[mid,tid]=ex
            for pid,(s,e) in ex.items():
                if pid not in players:ad["unknown_player_appearances"]+=1;continue
                role=ROLES.get(players[pid]["role"]["name"])
                if role is None:ad["goalkeeper_appearances"]+=1;continue
                if s==e:ad["zero_nominal_minute_appearances"]+=1;continue
                ledger[mid,tid,pid]=[s,e,Counter({k:0 for k in COUNTS})]
    if len(team_ids)!=nteam:raise ValueError("team inventory")
    for e in es:
        mid,tid,pid,eid=map(int,(e["matchId"],e["teamId"],e["playerId"],e["id"]))
        if eid in used_event_ids:raise ValueError("duplicate event ID")
        used_event_ids.add(eid)
        if mid not in ms or str(tid) not in ms[mid]["teamsData"]:raise ValueError("event team identity")
        tm=e["eventSec"];period=e["matchPeriod"]
        if not isinstance(tm,(float,int)) or not math.isfinite(tm) or tm<0:raise ValueError("event clock")
        if period in ("E1","E2","P"):
            if ms[mid]["duration"]=="Regular":raise ValueError("extra period in regular match")
            ad["excluded_extra_time_or_shootout"]+=1;continue
        if period not in ("1H","2H"):raise ValueError("unknown event period")
        if tm>2700:ad["excluded_stoppage_events"]+=1;continue
        if (mid,tid) not in all_exposure:ad["excluded_team_match_events"]+=1;continue
        if pid==0:ad["unassigned_events"]+=1;continue
        key=(mid,tid,pid)
        if key not in ledger:ad["outside_outfield_positive_exposure_events"]+=1;continue
        s,e_end,c=ledger[key];t=(45 if period=="2H" else 0)+tm/60
        if t<s-1 or t>e_end+1:ad["outside_nominal_interval_events"]+=1;continue
        ad["included_outfield_events"]+=1
        event_counts(e,c,ad)
    categories=("excluded_extra_time_or_shootout","excluded_stoppage_events","excluded_team_match_events","unassigned_events","outside_outfield_positive_exposure_events","outside_nominal_interval_events","included_outfield_events")
    if sum(ad[k] for k in categories)!=nevents:raise ValueError("event accounting")
    parts=defaultdict(list)
    for (mid,tid,pid),(s,e,c) in ledger.items():
        if not(c["long_passes"]<=c["pass_geometry"]<=c["open_passes"] and c["crosses"]<=c["open_passes"] and c["wide_events"]<=c["location_events"] and c["shot_goals"]<=c["nonpenalty_shots"]):raise ValueError("denominator invariant")
        parts[tournament,tid,pid,ROLES[players[pid]["role"]["name"]]].append((mid,e-s,dict(c)))
    ad.update({"source_events":nevents,"matches":nmatches,"teams":nteam,"outfield_appearances":len(ledger),"profile_keys":len(parts)})
    # Require both valid sides for the same cohort in both model spaces.
    totals=team_totals(parts);records={};excluded=set()
    for key,pp in sorted(parts.items()):
        valid=[];contexts=[]
        for p in pp:
            c=match_context(key,p,totals,fixtures)
            if c is None:ad["excluded_context_appearances"]+=1;excluded.add(p[0]);continue
            valid.append(p);contexts.append(c);ad["included_context_appearances"]+=1
        if not valid:continue
        minutes,c=combine(valid)
        context=np.average(np.array(contexts),axis=0,weights=[p[1] for p in valid])
        records[key]={**profile_metadata(key,players,teams),"minutes":minutes,"matches":len(valid),"context":compact(context),"values":values(minutes,c)}
    if ad["outfield_appearances"]!=ad["included_context_appearances"]+ad["excluded_context_appearances"]:raise ValueError("context accounting")
    ad["context_excluded_fixtures"]=len(excluded)
    return records,dict(sorted(ad.items())),set(ms)
def neutral_context(context,model):
    # Unknown domestic league; administrative home designation in cups is not home advantage.
    # Set home and ALL league variables to frozen training means, both domains.
    if len(context)!=7 or len(model["center"])!=12:raise ValueError("context shape")
    return list(context[:6])+list(model["center"][6:])
def residual(z,context,model):
    return compact(np.asarray(z)-predict(np.asarray([neutral_context(context,model)]),model)[0])
def source_row(r,a):
    h=r[8];f=a["roles"][r[3]]
    return {"id":r[2],"league":r[0],"teamId":r[1],"role":r[3],"name":r[4],"fullName":r[5],"team":r[6],
            "minutes":h[0],"matches":h[1],"context":h[2],"baseline":h[3],"contextAdjusted":residual(h[3],h[2],f["context_model"]),"raw":h[5]}
def target_row(r,a):
    f=a["roles"][r["role"]];fs=f["features"];v=r["values"]
    if not all(v[x["name"]] is not None for x in fs):return None
    z=compact(vector(v,fs));raw=compact([v[x["name"]] for x in fs])
    return {k:x for k,x in r.items() if k!="values"}|{"raw":raw,"baseline":z,"contextAdjusted":residual(z,r["context"],f["context_model"])}
def passes_gate(r,gate):
    m,n=GATES[gate];return r["minutes"]>=m and r["matches"]>=n
def matrices(rows,mode):
    col="baseline" if mode=="baseline" else "contextAdjusted"
    return np.array([p["club"][col] for p in rows]),np.array([p["international"][col] for p in rows])
def calculate(rows,weights,mode):
    # Common-candidate within-domain retrieval; identity retrieval in opposite direction includes query.
    n=len(rows)
    if n<=K:return None,[]
    ids=np.array([p["id"] for p in rows]);C,T=matrices(rows,mode);details=[]
    for i,p in enumerate(rows):
        a=ranking(C[i],C,ids,ids[i],weights,K);b=ranking(T[i],T,ids,ids[i],weights,K)
        aa=[int(ids[j]) for j in a];bb=[int(ids[j]) for j in b]
        both=sorted(set(aa)&set(bb));cross=list(np.argsort(np.sum((C-T[i])**2*weights,axis=1),kind="stable"))
        rank=cross.index(i)+1
        details.append({"id":p["id"],"club_top5":aa,"international_top5":bb,"overlap":len(both),"identity_rank":rank,
                        "identity_distance":round(float(np.sqrt(np.sum((C[i]-T[i])**2*weights))),8)})
    o=[d["overlap"] for d in details];r=[d["identity_rank"] for d in details]
    return {"n":n,"top5_overlap_pct":pct(np.mean(o)/K),"zero_overlap_pct":pct(np.mean(np.array(o)==0)),
            "top1_retained_pct":pct(np.mean([d["club_top5"][0]==d["international_top5"][0] for d in details])),
            "chance_overlap_pct":round(100*K/(n-1),4),"identity_top1_pct":pct(np.mean(np.array(r)<=1)),
            "identity_top5_pct":pct(np.mean(np.array(r)<=5)),"identity_top10_pct":pct(np.mean(np.array(r)<=10)),
            "identity_mrr":round(float(np.mean(1/np.array(r))),6),"identity_chance_top5_pct":round(100*min(5,n)/n,4),
            "identity_median_rank":float(np.median(r))},details
def clip_rate(rows,features,key):
    if not rows:return None
    return pct(np.mean([not f["clip_low"]<=transformed(p[key]["raw"][j],f["transform"])<=f["clip_high"] for p in rows for j,f in enumerate(features)]))
def make_comparison(target,club,a):
    rows=[];coverage=Counter()
    for r in target.values():
        if not passes_gate(r,"relaxed"):continue
        coverage["target_relaxed_exposure"]+=1
        t=target_row(r,a)
        if t is None:coverage["target_missing_features"]+=1;continue
        coverage["target_relaxed_features"]+=1
        c=club.get(t["id"])
        if c is None:coverage["target_no_club_holdout_identity"]+=1;continue
        if t["role"]!=c[3]:raise ValueError("cross-domain role mismatch")
        rows.append({"id":t["id"],"name":t["name"],"fullName":t["fullName"],"role":t["role"],"club":source_row(c,a),"international":t})
    rows.sort(key=lambda r:r["id"])
    if len({r["id"] for r in rows})!=len(rows):raise ValueError("not unique target identity")
    coverage["gates"]={}
    results={}
    for gate in GATES:
        gate_target=[r for r in target.values() if passes_gate(r,gate)]
        gate_features=[r for r in gate_target if all(r["values"][f["name"]] is not None for f in a["roles"][r["role"]]["features"])]
        coverage["gates"][gate]={"target_exposure":len(gate_target),"target_features":len(gate_features),"common_identities":sum(passes_gate(r["international"],gate) for r in rows)}
        results[gate]={}
        for role in ROLE_NAMES:
            subset=[r for r in rows if r["role"]==role and passes_gate(r["international"],gate)]
            fs=a["roles"][role]["features"];w=np.array([f["weight"] for f in fs])
            rec={"n":len(subset),"club_clipped_feature_pct":clip_rate(subset,fs,"club"),"international_clipped_feature_pct":clip_rate(subset,fs,"international")}
            for mode in MODES:
                metrics,detail=calculate(subset,w,mode);rec[mode]=metrics
                if gate=="primary":rec[mode+"_details"]=detail
            results[gate][role]=rec
    return rows,results,dict(coverage)
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--raw",type=Path,default=Path("data/wyscout/raw"));parser.add_argument("--out",type=Path,default=Path("output/phase11"));args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    source=acquire(args.raw);a,rows,fit_hash=load_frozen();club=club_reference(rows)
    if len(club)<1000:raise ValueError("club cohort")
    players=keyed(json.loads((args.raw/"players.json").read_text()),"wyId");teams=keyed(json.loads((args.raw/"teams.json").read_text()),"wyId")
    leagues=set(fixture_catalog(args.raw));used=set();all_results={};published={}
    for tid in TOURNAMENTS:
        target,accounting,ids=extract_target(args.raw,tid,players,teams,leagues,used);leagues.update(ids)
        p,results,coverage=make_comparison(target,club,a)
        all_results[tid]={"accounting":accounting,"coverage":coverage,"results":results}
        published[tid]=p
        print(tid,accounting,coverage,flush=True)
        for gate,rr in results.items():
            for role,r in rr.items():
                print(gate,role,r["n"],[(m,r[m]["top5_overlap_pct"],r[m]["identity_top5_pct"]) if r[m] else (m,None) for m in MODES],flush=True)
    metadata={"version":"0.11.0","dataset_doi":DOI,"paper_doi":PAPER,"licence":LICENSE,"source_manifest":source,
              "frozen_phase10_sha256":fit_hash,"frozen_phase10_version":a["version"],"training_profiles":a["profiles"],
              "club_reference_identities":len(club),"gates":{k:{"minutes":v[0],"matches":v[1]} for k,v in GATES.items()},
              "features":{r:a["roles"][r]["features"] for r in ROLE_NAMES},"context_fields":list(CONTEXT_FIELDS),
              "video_reviews_completed":0,"independent_scout_labels":0,"no_refit":True,"neutralized":["home_share","league_indicators"],
              "primary_tournament":"world2018","reference_period":"2018-01-01 to end of 2017/18 league season"}
    audit={**metadata,"status":"PASS","tournaments":all_results,"limits":["Same provider, different match domain, not another league season","World Cup follows club holdout; Euro 2016 is retrospective","Retrospective common identities; not prospective discovery", "International exposure differs from club exposure; extra time and shootouts excluded","League/home context set to frozen training means in both domains; not exact Phase 10 adjusted space","Identity retrieval and neighbourhood persistence are stability proxies, not sporting validation"]}
    payload={**{k:v for k,v in metadata.items() if k!="source_manifest"},"tournaments":{tid:{"results":{g:{r:{k:v for k,v in rec.items() if not k.endswith("_details")} for r,rec in rs.items()} for g,rs in a1["results"].items()},"accounting":a1["accounting"],"coverage":a1["coverage"],"profiles":published[tid]} for tid,a1 in all_results.items()}}
    for name,obj in [("transfer_audit.json",audit),("transfer_payload.json",payload)]:
        (args.out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2 if "audit" in name else None,allow_nan=False)+"\n")
if __name__=="__main__":main()
