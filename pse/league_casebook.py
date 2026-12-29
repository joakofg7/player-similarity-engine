"""Phase 8 temporal replication and three historical scouting dossiers (CC BY 4.0-derived)."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import math
import statistics
import zipfile

from .league import (DOI, PAPER, LICENSE, LEAGUES, acquire, extract, decode_archive, keyed,
                     combine, values, fit_role, vector, ranking, decode_catalog_name, np)

# Protocol fixed before running the comparisons. Time, not round number, handles postponed fixtures.
CUTOFF = "2018-01-01 00:00:00"
MIN_MINUTES = 450
MIN_MATCHES = 5
K = 5
ANCHORS = (
    ("germany", 14795, "DEF", "build_up_defender"),
    ("spain", 8287, "MID", "midfield_connector"),
    ("england", 15808, "FWD", "link_forward"),
)

def fixture_catalog(raw):
    result = {}
    with zipfile.ZipFile(Path(raw)/"matches.zip") as z:
        for league,(country,*_) in LEAGUES.items():
            items=keyed(decode_archive(z,"matches",country),"wyId")
            for mid,m in items.items():
                if mid in result: raise ValueError("duplicate match across leagues")
                result[mid]={"league":league,"date":m["dateutc"],"gameweek":m["gameweek"],
                             "label":decode_catalog_name(m["label"]),"teams":m["teamsData"]}
    return result

def partition(parts, fixtures, cutoff=CUTOFF):
    seen=set(); before=[]; after=[]
    for part in parts:
        mid=part[0]
        if mid in seen: raise ValueError("duplicate player-club-match")
        seen.add(mid)
        (before if fixtures[mid]["date"]<cutoff else after).append(part)
    return before,after

def summarize(parts):
    if len(parts)<MIN_MATCHES:return None
    minutes,c=combine(parts)
    if minutes<MIN_MINUTES:return None
    return {"minutes":minutes,"matches":len(parts),"values":values(minutes,c),"parts":parts}

def profile_metadata(key, players, teams):
    league,tid,pid,role=key;p=players[pid]
    name=" ".join(x for x in (p.get("firstName"),p.get("middleName"),p.get("lastName")) if x).strip()
    return {"league":league,"teamId":tid,"id":pid,"role":role,
            "name":decode_catalog_name(p.get("shortName") or name),
            "fullName":decode_catalog_name(name or p["shortName"]),
            "team":decode_catalog_name(teams[tid]["name"])}

def ready(record,spec):
    return record is not None and all(record["values"][f["name"]] is not None for f in spec)

def to_matrix(keys, records, spec):
    return np.vstack([vector(records[k]["values"],spec) for k in keys])

def order(q, qid, mat, keys, w, limit=None):
    ids=np.array([k[2] for k in keys])
    return ranking(q,mat,ids,qid,w,k=limit or len(keys))

def top_ids(q,qid,mat,keys,w,k=K):
    return [keys[i][2] for i in order(q,qid,mat,keys,w,k)]

def pct(x):
    return round(float(x)*100,2)

def view_matches(key,record,fixtures):
    """Two deterministic independent-window fixtures: first >=60 at home, first >=60 away."""
    if record is None:return []
    _,team,pid,_=key
    parts=sorted(record["parts"],key=lambda p:(fixtures[p[0]]["date"],p[0]))
    result=[]
    for side in ("home","away"):
        eligible=[p for p in parts if p[1]>=60 and fixtures[p[0]]["teams"][str(team)]["side"]==side]
        if not eligible:continue
        mid,mins,c=eligible[0];f=fixtures[mid]
        result.append({"matchId":mid,"date":f["date"][:10],"fixture":f["label"],"side":side,"minutes":mins})
    return result

def evaluate(train,test,meta,fixtures,anchors=ANCHORS):
    """No held-out values enter fitting or first-half retrieval."""
    if np is None:raise RuntimeError("Install requirements-phase4.txt")
    roles={};cases=[]
    for role in ("DEF","MID","FWD"):
        trainkeys=sorted(k for k in train if k[3]==role)
        spec=fit_role(role,[train[k] for k in trainkeys])
        trainkeys=[k for k in trainkeys if ready(train[k],spec)]
        common=[k for k in trainkeys if ready(test.get(k),spec)]
        w=np.array([f["weight"] for f in spec])
        if len({k[2] for k in common})<=K:raise ValueError("insufficient common identities")
        tm=to_matrix(trainkeys,train,spec); cm=to_matrix(common,train,spec); hm=to_matrix(common,test,spec)
        common_idx={k:i for i,k in enumerate(common)}
        train_idx={k:i for i,k in enumerate(trainkeys)}
        common_identity_count=len({k[2] for k in common})
        overlaps=[];unchanged_top1=0;available_counts=[];retained_counts=[]
        for i,k in enumerate(common):
            a=top_ids(cm[i],k[2],cm,common,w); b=top_ids(hm[i],k[2],hm,common,w)
            orig=top_ids(tm[train_idx[k]],k[2],tm,trainkeys,w)
            overlaps.append(len(set(a)&set(b))/K)
            unchanged_top1+=a[0]==b[0]
            eligible_ids={x[2] for x in common}
            available_counts.append(len(set(orig)&eligible_ids)/K)
            retained_counts.append(len(set(orig)&set(b))/K)
        roles[role]={"train_profiles":len(trainkeys),"train_identities":len({k[2] for k in trainkeys}),
                     "common_profiles":len(common),"common_identities":common_identity_count,
                     "common_profile_rate_pct":pct(len(common)/len(trainkeys)),
                     "mean_common_top5_overlap_pct":pct(statistics.mean(overlaps)),
                     "median_common_top5_overlap_pct":pct(statistics.median(overlaps)),
                     "zero_overlap_query_pct":pct(overlaps.count(0)/len(overlaps)),
                     "same_top1_pct":pct(unchanged_top1/len(common)),
                     "random_expected_overlap_pct":pct(K/(common_identity_count-1)),
                     "original_top5_identity_available_pct":pct(statistics.mean(available_counts)),
                     "original_top5_recovered_pct":pct(statistics.mean(retained_counts)),
                     "features":spec}
        for league,pid,arole,brief in anchors:
            if arole!=role:continue
            keys=[k for k in trainkeys if k[0]==league and k[2]==pid]
            if len(keys)!=1 or keys[0] not in common_idx:raise ValueError("anchor not uniquely eligible in both halves")
            q=keys[0];qi=train_idx[q];hi=common_idx[q]
            train_rank=order(tm[qi],pid,tm,trainkeys,w)
            top=train_rank[:K]
            control_rank=(len(train_rank)+1)//2 # predeclared median rank, no holdout inspection
            if control_rank<=K:raise ValueError("insufficient candidates for distinct median-rank contrast")
            control_ix=train_rank[control_rank-1]
            hrank=order(hm[hi],pid,hm,common,w)
            # Held-out best available profile per player identity. If the original club is absent,
            # mark absence even when the identity is available at another club.
            hpos={common[j][2]:n for n,j in enumerate(hrank,1)}
            hbest={common[j][2]:common[j] for j in hrank}
            detailed=[]
            def period(k,rec):
                return {"minutes":rec[k]["minutes"],"matches":rec[k]["matches"],
                        "raw":[rec[k]["values"][f["name"]] for f in spec]}
            for rank,j in [*enumerate(top,1),(control_rank,control_ix)]:
                k=trainkeys[j];delta=(tm[qi]-tm[j])**2*w;d=float(np.sqrt(sum(delta)))
                h=common_idx.get(k)
                detailed.append({**meta[k],"rank":rank,"distance":round(d,6),
                    "holdout_identity_rank":hpos.get(k[2]),"holdout_best_club":meta[hbest[k[2]]]["team"] if k[2] in hbest else None,
                    "same_club_holdout":h is not None,"holdout_distance_same_club":round(float(np.sqrt(np.sum((hm[hi]-hm[h])**2*w))),6) if h is not None else None,
                    "train":period(k,train),"test":period(k,test) if h is not None else None,
                    "largest_gaps":[{"feature":spec[i]["name"],"share_pct":round(float(delta[i]/sum(delta)*100),2) if sum(delta)>0 else 0} for i in sorted(range(len(delta)),key=lambda i:-delta[i])[:3]],
                    "review_fixtures":view_matches(k,test.get(k) if h is not None else None,fixtures)})
            cases.append({"brief":brief,"reference":{**meta[q],"train":period(q,train),"test":period(q,test),
                         "review_fixtures":view_matches(q,test[q],fixtures)},
                         "candidates":detailed[:K],"control":detailed[K],"candidate_pool_identities":roles[role]["train_identities"]-1,
                         "holdout_pool_identities":common_identity_count-1,
                         "original_top5_recovered":sum(x["holdout_identity_rank"] is not None and x["holdout_identity_rank"]<=5 for x in detailed[:K]),
                         "review_status":"pending"})
    return roles,cases

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",type=Path,default=Path("data/wyscout/raw"))
    parser.add_argument("--out",type=Path,default=Path("output/phase8"))
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    source=acquire(args.raw);fixtures=fixture_catalog(args.raw)
    ledger,players,teams,coverage=extract(args.raw)
    train={};test={};meta={}
    for k,parts in sorted(ledger.items()):
        a,b=partition(parts,fixtures);p=summarize(a);q=summarize(b)
        if p:train[k]=p;meta[k]=profile_metadata(k,players,teams)
        if q:test[k]=q
    roles,cases=evaluate(train,test,meta,fixtures)
    audit={"status":"PASS","version":"0.8.0","dataset_doi":DOI,"paper_doi":PAPER,"licence":LICENSE,
           "cutoff_utc":CUTOFF,"min_minutes_per_period":MIN_MINUTES,"min_matches_per_period":MIN_MATCHES,
           "selected_anchors":[{"league":a,"id":b,"role":c,"brief":d} for a,b,c,d in ANCHORS],
           "protocol":{"fit":"train-only eligible player-club profiles","shortlist":"train-only eligibility, original top-five distinct identities","evaluation":"retrospective common player-club eligibility, frozen train transform and weights, no PCA ranking","baseline":"random top-five identities from the same common cohort; expected overlap 5 / eligible distinct candidates","video":"pending independent qualitative review; compare top-ranked candidate(s) and training-median control, with ranks hidden; no video scores generated"},
           "source_manifest":source,"matches_before":sum(f["date"]<CUTOFF for f in fixtures.values()),"matches_after":sum(f["date"]>=CUTOFF for f in fixtures.values()),
           "coverage":coverage,"roles":roles,"cases":cases,
           "limitations":["One historical season; two windows in the same competitions, not future-season or external provider generalization","Temporal agreement tests reproducibility, not sporting accuracy or transfer success","Common cohort excludes players without sufficient exposure at same club in both periods; original-shortlist recoverability also reported","Positions are broad catalogue labels, no tracking, pressing or xG","No independent blinded human labels or full-match video review yet"]}
    dest=args.out/"casebook.json";dest.write_text(json.dumps(audit,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    for role,r in roles.items():print(role,{k:v for k,v in r.items() if k!="features"},flush=True)
    for c in cases:print(c["reference"]["name"],[(r["name"],r["team"],r["holdout_identity_rank"]) for r in c["candidates"]],flush=True)

if __name__=="__main__":main()
