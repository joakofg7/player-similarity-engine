"""Phase 10: retrospective opportunity-context residualization. Wyscout-derived only."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import math

from .league import LEAGUES, DOI, PAPER, LICENSE, acquire, extract, combine, values, fit_role, vector, ranking, np
from .league_casebook import CUTOFF, MIN_MINUTES, MIN_MATCHES, K, ANCHORS, fixture_catalog, profile_metadata, ready, summarize

RIDGE_ALPHA = 0.20  # fixed BEFORE evaluating; normalized objective mean squared error + alpha||beta||²
CLIP_Z = 3.0
CONTEXT_FIELDS = ("peer_passes_per90", "opponent_passes_per90", "peer_long_share", "opponent_long_share",
                  "peer_origin_x_share", "opponent_origin_x_share", "home_share")
LEAGUE_FIELDS = tuple(sorted(LEAGUES))
ROOT = Path(__file__).resolve().parents[1]

def team_totals(ledger):
    totals = defaultdict(lambda: [0, Counter()])
    for (league,team,_,_),parts in ledger.items():
        for mid,mins,c in parts:
            t=totals[league,mid,team]; t[0]+=mins;t[1].update(c)
    return totals

def team_context(minutes,counts):
    if minutes<=0 or counts["pass_geometry"]<20 or counts["location_events"]<20:
        return None
    return (90*counts["open_passes"]/minutes, counts["long_passes"]/counts["pass_geometry"],
            counts["x_sum"]/(100*counts["location_events"]))

def match_context(key,part,totals,fixtures):
    """Use whole-match observed outfield peer and opponent totals, excluding the query's own contribution."""
    league,tid,_,_=key;mid,mins,counts=part
    f=fixtures[mid];team=f["teams"];others=[int(k) for k in team if int(k)!=tid]
    if f["league"]!=league or len(others)!=1 or str(tid) not in team:raise ValueError("fixture identity mismatch")
    own=totals.get((league,mid,tid));opp=totals.get((league,mid,others[0]))
    if own is None or opp is None:return None
    peer=own[1].copy();peer.subtract(counts)
    if any(v < -1e-8 for v in peer.values()):raise ValueError("negative leave-player-out count")
    a=team_context(own[0]-mins,peer);b=team_context(opp[0],opp[1])
    if a is None or b is None:return None
    return (a[0],b[0],a[1],b[1],a[2],b[2],float(team[str(tid)]["side"]=="home"))

def aggregate(parts, contexts):
    r=summarize(parts)
    if r is None:return None
    mat=np.array(contexts,dtype=float);weights=np.array([p[1] for p in parts],dtype=float)
    if mat.shape!=(len(parts),len(CONTEXT_FIELDS)) or not np.isfinite(mat).all():raise ValueError("bad context")
    r["context"]=np.average(mat,axis=0,weights=weights).tolist()
    return r

def build_windows(ledger,players,teams,fixtures):
    totals=team_totals(ledger);periods=[{},{}];meta={};audit=Counter();excluded=set()
    for key,parts in sorted(ledger.items()):
        selected=[[],[]];ctx=[[],[]]
        for p in parts:
            audit["source_player_match_records"]+=1
            j=int(fixtures[p[0]]["date"]>=CUTOFF)
            c=match_context(key,p,totals,fixtures)
            if c is None:
                audit["excluded_context_player_match_records"]+=1;excluded.add(p[0]);continue
            audit["included_player_match_records"]+=1
            audit["included_opening" if j==0 else "included_holdout"]+=1
            selected[j].append(p);ctx[j].append(c)
        for j in (0,1):
            r=aggregate(selected[j],ctx[j])
            if r is not None:
                periods[j][key]=r
                meta[key]=profile_metadata(key,players,teams)
    if audit["source_player_match_records"]!=audit["included_player_match_records"]+audit["excluded_context_player_match_records"]:raise ValueError("context accounting")
    audit["distinct_fixtures_with_exclusion"]=len(excluded)
    audit["opening_exposure_eligible"]=len(periods[0]);audit["holdout_exposure_eligible"]=len(periods[1])
    return *periods,meta,dict(audit)

def context_matrix(keys,records):
    return np.array([records[k]["context"]+[float(k[0]==l) for l in LEAGUE_FIELDS] for k in keys],dtype=float)

def fit_context(X,Y,alpha=RIDGE_ALPHA):
    """Fit context scaler/intercept/ridge from opening-window profiles only."""
    if not(np.isfinite(X).all() and np.isfinite(Y).all() and X.shape[0]==Y.shape[0] and alpha>0):raise ValueError("invalid fit input")
    center=X.mean(axis=0);scale=X.std(axis=0)
    scale=np.where(scale>1e-9,scale,1.)
    Z=np.clip((X-center)/scale,-CLIP_Z,CLIP_Z)
    zmean=Z.mean(axis=0);ymean=Y.mean(axis=0)
    A=Z-zmean;B=Y-ymean
    beta=np.linalg.solve(A.T@A+len(X)*alpha*np.eye(X.shape[1]),A.T@B)
    intercept=ymean-zmean@beta
    return {"center":center.tolist(),"scale":scale.tolist(),"intercept":intercept.tolist(),"beta":beta.tolist(),"alpha":alpha,"clip":CLIP_Z}

def predict(X,model):
    Z=np.clip((X-np.array(model["center"]))/np.array(model["scale"]),-model["clip"],model["clip"])
    return Z@np.array(model["beta"])+np.array(model["intercept"])

def top(q,qid,mat,keys,w,k=K):
    ids=np.array([key[2] for key in keys])
    return [keys[i][2] for i in ranking(q,mat,ids,qid,w,k)]

def top_indices(q,qid,mat,keys,w,k=K):
    return ranking(q,mat,np.array([key[2] for key in keys]),qid,w,k)

def proportion(v):return round(float(np.mean(v))*100,4)
def identity_fraction(a,b):return len(set(a)&set(b))/K

def evaluate_one(opening,holdout,keys,common,w):
    """Original opening retrieval vs common retrospective cohort; use identical candidate sets for both models."""
    idx={k:i for i,k in enumerate(keys)}
    opening_common=opening[[idx[k] for k in common]]
    te=[];zero=[];top1=[];ret=[];available=[];same_open=[];same_holdout=[]
    common_ids={k[2] for k in common}
    for i,k in enumerate(common):
        ai=top_indices(opening_common[i],k[2],opening_common,common,w)
        bi=top_indices(holdout[i],k[2],holdout,common,w)
        a=[common[j][2] for j in ai];b=[common[j][2] for j in bi]
        orig=top(opening[idx[k]],k[2],opening,keys,w)
        overlap=identity_fraction(a,b);te.append(overlap);zero.append(overlap==0);top1.append(a[0]==b[0])
        ret.append(identity_fraction(orig,b));available.append(len(set(orig)&common_ids)/K)
        same_open.append(sum(common[j][0]==k[0] for j in ai)/K)
        same_holdout.append(sum(common[j][0]==k[0] for j in bi)/K)
    return {"common_top5_overlap_pct":proportion(te),"zero_overlap_pct":proportion(zero),
            "same_top1_pct":proportion(top1),"original_top5_recovered_pct":proportion(ret),
            "original_top5_available_pct":proportion(available),
            "same_league_top5_opening_pct":proportion(same_open),"same_league_top5_holdout_pct":proportion(same_holdout)}

def reconstruction_r2(y,pred,train_mean):
    # Test R² is relative to opening-window mean prediction; may be negative.
    den=np.sum((y-train_mean)**2,axis=0);num=np.sum((y-pred)**2,axis=0)
    return [None if d<=1e-12 else round(float(1-n/d),6) for n,d in zip(num,den)]

def compact(v):return [round(float(x),10) for x in v]

def evaluate(train,test,meta):
    roles={};profiles=[];cases=[]
    for role in ("DEF","MID","FWD"):
        keys=sorted(k for k in train if k[3]==role)
        spec=fit_role(role,[train[k] for k in keys])
        keys=[k for k in keys if ready(train[k],spec)]
        common=[k for k in keys if ready(test.get(k),spec)]
        if len({k[2] for k in common})<=K:raise ValueError("insufficient common identities")
        weights=np.array([f["weight"] for f in spec])
        Y=np.vstack([vector(train[k]["values"],spec) for k in keys])
        H=np.vstack([vector(test[k]["values"],spec) for k in common])
        X=context_matrix(keys,train);U=context_matrix(common,test)
        model=fit_context(X,Y);P=predict(X,model);Q=predict(U,model)
        # Keep identical baseline feature units and weights. No residual rescaling or holdout tuning.
        A=Y-P;B=H-Q
        baseline=evaluate_one(Y,H,keys,common,weights)
        adjusted=evaluate_one(A,B,keys,common,weights)
        idx={k:i for i,k in enumerate(keys)};ci={k:i for i,k in enumerate(common)}
        agreement=[]
        for i,k in enumerate(common):
            a=top(H[i],k[2],H,common,weights);b=top(B[i],k[2],B,common,weights)
            agreement.append(identity_fraction(a,b))
        role_rec={"features":spec,"context_model":model,"opening_profiles":len(keys),"common_profiles":len(common),
                  "opening_identities":len({k[2] for k in keys}),"common_identities":len({k[2] for k in common}),
                  "baseline":baseline,"adjusted":adjusted,"holdout_model_agreement_pct":proportion(agreement),
                  "chance_pct":round(100*K/(len({k[2] for k in common})-1),4),
                  "context_r2_opening":reconstruction_r2(Y,P,Y.mean(axis=0)),
                  "context_r2_holdout":reconstruction_r2(H,Q,Y.mean(axis=0))}
        roles[role]=role_rec
        for i,k in enumerate(keys):
            rec=meta[k]
            def pack(r,z,a):
                return {"minutes":r["minutes"],"matches":r["matches"],"context":compact(r["context"]),
                        "baseline":compact(z),"adjusted":compact(a),"raw":compact([r["values"][f["name"]] for f in spec])}
            profiles.append({**rec,"opening":pack(train[k],Y[i],A[i]),"holdout":pack(test[k],H[ci[k]],B[ci[k]]) if k in ci else None})
        for league,pid,r,brief in ANCHORS:
            if r!=role:continue
            qs=[k for k in common if k[0]==league and k[2]==pid]
            if len(qs)!=1:raise ValueError("anchor not uniquely comparable")
            k=qs[0];i=idx[k];j=ci[k]
            entry={"brief":brief,"role":role,"reference":meta[k]["name"],"reference_id":pid}
            for label,mat,cs,query,query_hold in [
                    ("baseline",Y,H,Y[i],H[j]),("adjusted",A,B,A[i],B[j])]:
                ranks=top_indices(query,pid,mat,keys,weights)
                later=top_indices(query_hold,pid,cs,common,weights,k=len(common))
                later_rank={common[ix][2]:n for n,ix in enumerate(later,1)}
                entry[label]=[{"id":keys[ix][2],"teamId":keys[ix][1],"league":keys[ix][0],"name":meta[keys[ix]]["name"],"team":meta[keys[ix]]["team"],
                               "opening_rank":n,"holdout_rank":later_rank.get(keys[ix][2]),
                               "distance":round(float(np.sqrt(np.sum((query-mat[ix])**2*weights))),8)} for n,ix in enumerate(ranks,1)]
            cases.append(entry)
        print(role,len(keys),len(common),"overlap",baseline["common_top5_overlap_pct"],adjusted["common_top5_overlap_pct"],flush=True)
    return roles,profiles,cases

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",type=Path,default=Path("data/wyscout/raw"))
    parser.add_argument("--out",type=Path,default=Path("output/phase10"))
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    manifest=acquire(args.raw);fixtures=fixture_catalog(args.raw)
    ledger,players,teams,coverage=extract(args.raw)
    train,test,meta,accounting=build_windows(ledger,players,teams,fixtures)
    roles,profiles,cases=evaluate(train,test,meta)
    audit={"status":"PASS","version":"0.10.0","dataset_doi":DOI,"paper_doi":PAPER,"licence":LICENSE,"source_manifest":manifest,
           "cutoff_utc":CUTOFF,"min_minutes":MIN_MINUTES,"min_matches":MIN_MATCHES,"context_fields":list(CONTEXT_FIELDS),
           "league_fields":list(LEAGUE_FIELDS),"ridge_alpha":RIDGE_ALPHA,"clip_z":CLIP_Z,"coverage":coverage,"accounting":accounting,
           "roles":roles,"cases":cases,"profiles":len(profiles),"common_profiles":sum(p["holdout"] is not None for p in profiles),
           "video_reviews_completed":0,"independent_scout_labels":0,
           "limitations":["One historical season; no independent scouting labels or video validation","Whole-fixture observed peer/opponent context, excludes player from own totals; not concurrent tracking or possession",
                          "League indicators capture dataset associations, not league strength or causal tactical effects","Common cohort is retrospective; not prospective validation",
                          "Fixed regularization and equal baseline/residual weights; no hyperparameter tuning on holdout","Adjustment may remove genuinely relevant style differences; no automatic replacement of existing model"]}
    payload={"version":audit["version"],"cutoff_utc":CUTOFF,"dataset_doi":DOI,"paper_doi":PAPER,"licence":LICENSE,
             "context_fields":list(CONTEXT_FIELDS),"roles":{r:{k:v for k,v in x.items() if k!="context_model"} for r,x in roles.items()},
             "profiles":profiles,"cases":cases,"video_reviews_completed":0,"independent_scout_labels":0}
    (args.out/"context_audit.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    (args.out/"context_payload.json").write_text(json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False))
    print("PASS",accounting,"profiles",audit["profiles"],"common",audit["common_profiles"],flush=True)
if __name__=="__main__":main()
