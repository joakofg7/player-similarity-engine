"""Role-specific weighted PCA and guarded, exploratory K-means archetypes."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from itertools import combinations
import json
import math
from pathlib import Path
import warnings

import numpy as np
from scipy.optimize import linear_sum_assignment
import scipy
import sklearn
import joblib
import threadpoolctl
from sklearn.cluster import KMeans
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import adjusted_rand_score, silhouette_score
from threadpoolctl import threadpool_limits

from .similarity import SimilarityEngine, squared_distance
from .source import REVISION, digest
from .style import spearman

VERSION = "0.4.0"
SEED = 20261222
RESAMPLES = 30
SAMPLE_FRACTION = .8
MIN_IDENTITIES = 25
MIN_CLUSTER_IDENTITIES = 5
MIN_CLUSTER_FRACTION = .10
MIN_SILHOUETTE = .25
MIN_MEDIAN_ARI = .65
MIN_P10_ARI = .40
MIN_VALID_FRACTION = .80
K_VALUES = (2, 3, 4, 5)
N_INIT = 20


def rounded(value):
    return round(float(value), 8)


def weighted_matrix(profiles, spec):
    z = np.asarray([p.normalized for p in profiles], dtype=np.float64)
    weights = np.asarray([f.weight for f in spec.features], dtype=np.float64)
    if z.ndim != 2 or not np.isfinite(z).all() or z.shape[1] != len(weights):
        raise ValueError("Invalid feature matrix")
    if not np.isfinite(weights).all() or np.any(weights <= 0):
        raise ValueError("Invalid feature weights")
    return z, weights, z * np.sqrt(weights)


@dataclass
class PCAResult:
    center: np.ndarray
    components: np.ndarray
    variance_ratio: np.ndarray
    scores: np.ndarray
    singular_values: np.ndarray


def fit_pca(x):
    """Mean-center already weighted features; orient each axis by its largest loading."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 2 or min(x.shape) < 2 or not np.isfinite(x).all():
        raise ValueError("PCA requires a finite matrix with at least two rows and features")
    center = x.mean(axis=0)
    _, singular, vt = np.linalg.svd(x-center, full_matrices=False)
    if singular[0] <= 1e-12:
        raise ValueError("PCA requires nonzero variation")
    for row in vt:
        if row[np.argmax(np.abs(row))] < 0:
            row *= -1
    return PCAResult(center, vt, singular**2 / np.sum(singular**2), (x-center) @ vt.T, singular)


def pair_distances(x):
    return np.linalg.norm(x[:,None,:]-x[None,:,:], axis=2)


def best_distinct(distances, ids, i, k=5):
    """Match Phase 3's identity exclusion and deterministic best-profile convention."""
    seen = {ids[i]}
    found = []
    for j in sorted(range(len(ids)), key=lambda j: (distances[i,j],j)):
        if ids[j] not in seen:
            found.append(ids[j])
            seen.add(ids[j])
            if len(found)==k:
                break
    return set(found)


def pca_diagnostics(x, pca, ids, samples):
    full, projected = pair_distances(x), pair_distances(pca.scores[:,:2])
    pairs = [(i,j) for i,j in combinations(range(len(ids)),2) if ids[i]!=ids[j]]
    orig = [float(full[i,j]) for i,j in pairs]
    reduced = [float(projected[i,j]) for i,j in pairs]
    recall = []
    for i in range(len(ids)):
        exact = best_distinct(full,ids,i)
        approx = best_distinct(projected,ids,i)
        if exact:
            recall.append(len(exact & approx)/len(exact))
    overlap = []
    for mask in samples:
        sub = fit_pca(x[mask])
        # Average squared cosine of principal angles: 1 = same two-dimensional subspace.
        overlap.append(float(np.sum((pca.components[:2] @ sub.components[:2].T)**2)/2))
    denominator = sum(v*v for v in orig)
    corr = spearman(orig,reduced)
    return {
        "variance_ratio":[rounded(v) for v in pca.variance_ratio],
        "variance_2d":rounded(sum(pca.variance_ratio[:2])),
        "pairwise_distance_spearman":None if corr is None else rounded(corr),
        "relative_distance_stress":rounded(math.sqrt(sum((a-b)**2 for a,b in zip(orig,reduced))/denominator)),
        "distinct_top5_recall_mean":rounded(np.mean(recall)),
        "subspace_overlap_median":rounded(np.median(overlap)),
        "subspace_overlap_p10":rounded(np.quantile(overlap,.10)),
        "reference_pairs":len(pairs),
        "map_warning":"Visual projection only. Exact neighbours always use all weighted style dimensions.",
    }


def identity_samples(ids, role_index):
    unique = np.unique(ids)
    rng = np.random.default_rng(SEED+role_index)
    size = min(len(unique)-1,max(2,math.floor(SAMPLE_FRACTION*len(unique))))
    return [np.isin(ids,rng.choice(unique,size=size,replace=False)) for _ in range(RESAMPLES)]


def fit_kmeans(x,k,seed):
    if len(np.unique(x,axis=0)) < k:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model=KMeans(n_clusters=k, n_init=N_INIT, random_state=seed, algorithm="lloyd").fit(x)
    return model if len(np.unique(model.labels_))==k else None


def canonical_labels(model, x):
    # Stable label ordering within a role: lexicographic centroid coordinates.
    order=sorted(range(len(model.cluster_centers_)),key=lambda i:tuple(model.cluster_centers_[i]))
    remap=np.empty(len(order),dtype=int)
    remap[order]=np.arange(len(order))
    return remap[model.predict(x)],model.cluster_centers_[order]


def align_on_training(base, observed, train, k):
    matrix=np.zeros((k,k),dtype=int)
    np.add.at(matrix,(base[train],observed[train]),1)
    target,source=linear_sum_assignment(-matrix)
    mapping=np.empty(k,dtype=int)
    mapping[source]=target
    return mapping[observed]


def evaluate_k(x, ids, masks, k, role_index):
    model=fit_kmeans(x,k,SEED+100*role_index+k)
    if model is None:
        return {"k":k,"accepted":False,"reasons":["degenerate_full_fit"]},None
    labels,centers=canonical_labels(model,x)
    profile_counts=[int(np.sum(labels==j)) for j in range(k)]
    identity_counts=[int(len(np.unique(ids[labels==j]))) for j in range(k)]
    if not all(profile_counts):
        return {"k":k,"accepted":False,"reasons":["degenerate_full_predict"]},None
    min_profiles=max(MIN_CLUSTER_IDENTITIES,math.ceil(MIN_CLUSTER_FRACTION*len(x)))
    silhouette=float(silhouette_score(x,labels))
    aris=[]; holdout_hits=np.zeros(len(x),dtype=int); holdout_tries=np.zeros(len(x),dtype=int)
    total_hits=0; total_tries=0
    for i,mask in enumerate(masks):
        candidate=fit_kmeans(x[mask],k,SEED+1000*role_index+100*k+i)
        if candidate is None:
            continue
        train_labels=candidate.labels_
        if any(len(np.unique(ids[mask][train_labels==j]))<3 for j in range(k)):
            continue
        predicted=candidate.predict(x)
        aris.append(float(adjusted_rand_score(labels,predicted)))
        matched=align_on_training(labels,predicted,mask,k)
        holdout=~mask
        hits=(matched[holdout]==labels[holdout])
        holdout_hits[holdout]+=hits
        holdout_tries[holdout]+=1
        total_hits+=int(hits.sum())
        total_tries+=int(holdout.sum())
    valid=len(aris)
    med=float(np.median(aris)) if valid else -1.
    p10=float(np.quantile(aris,.10)) if valid else -1.
    gates={
        "minimum_cluster_profiles":min(profile_counts)>=min_profiles,
        "minimum_distinct_identities_per_cluster":min(identity_counts)>=MIN_CLUSTER_IDENTITIES,
        "silhouette":silhouette>=MIN_SILHOUETTE,
        "median_resample_ari":med>=MIN_MEDIAN_ARI,
        "p10_resample_ari":p10>=MIN_P10_ARI,
        "valid_resamples":valid>=math.ceil(MIN_VALID_FRACTION*len(masks)),
    }
    # Keep unrounded values for gate and model selection; display is rounded separately.
    result={"k":k,"accepted":all(gates.values()),"reasons":[g for g,v in gates.items() if not v],
            "silhouette":silhouette,"median_resample_ari":med if valid else None,"p10_resample_ari":p10 if valid else None,
            "valid_resamples":valid,"cluster_profiles":profile_counts,
            "cluster_distinct_identities":identity_counts,
            "inertia":float(model.inertia_),
            "heldout_profile_agreement":total_hits/total_tries if total_tries else None,
            "heldout_profile_predictions":total_tries}
    return result,(labels,centers,holdout_hits,holdout_tries)


def select_candidate(evaluations):
    accepted=[row for row in evaluations if row["accepted"]]
    return max(accepted,key=lambda row:(row["silhouette"],row["median_resample_ari"],-row["k"])) if accepted else None


def label_summary(z, labels, spec, centers):
    average=z.mean(axis=0)
    summaries=[]
    for j,center in enumerate(centers):
        mean=z[labels==j].mean(axis=0)
        diffs=mean-average
        order=sorted(range(len(diffs)),key=lambda i:(-abs(diffs[i]),spec.features[i].name))
        # Descriptive, not tactical labels; show explicitly directed differences.
        markers=[{"feature":spec.features[i].name,"mean_z_difference":rounded(diffs[i]),
                  "direction":"higher" if diffs[i]>0 else "lower" if diffs[i]<0 else "equal"}
                 for i in order[:3]]
        summaries.append({"cluster":j+1,"profiles":int(np.sum(labels==j)),
                          "centroid_normalized":[rounded(v) for v in mean],
                          "markers":markers})
    return summaries


def analyze_role(cohort,spec,role_index):
    ids=np.asarray([p.key.player_id for p in cohort])
    z,weights,x=weighted_matrix(cohort,spec)
    masks=identity_samples(ids,role_index)
    pca=fit_pca(x)
    diagnostic=pca_diagnostics(x,pca,ids,masks)
    evaluations=[]; models={}
    if len(np.unique(ids))>=MIN_IDENTITIES:
        for k in K_VALUES:
            row,model=evaluate_k(x,ids,masks,k,role_index)
            evaluations.append(row)
            models[k]=model
    chosen=select_candidate(evaluations)
    role_report={"profiles":len(cohort),"distinct_player_ids":int(len(np.unique(ids))),
                 "features":[f.name for f in spec.features],"pca":diagnostic,
                 "cluster_status":"accepted_exploratory" if chosen else "insufficient_identities" if not evaluations else "no_candidate_passed",
                 "candidate_evaluations":evaluations,"selected_k":chosen["k"] if chosen else None,
                 "archetypes":[]}
    role_model={"features":[f.name for f in spec.features],"weights":weights.tolist(),
                "pca_center_weighted":pca.center.tolist(),"pca_components_weighted":pca.components.tolist(),
                "explained_variance_ratio":pca.variance_ratio.tolist(),"selected_k":None,
                "cluster_centers_weighted":None}
    labels=None; hits=None; tries=None; margins=None
    if chosen:
        labels,centers,hits,tries=models[chosen["k"]]
        distances=np.linalg.norm(x[:,None,:]-centers[None,:,:],axis=2)
        sorted_dist=np.sort(distances,axis=1)
        margins=sorted_dist[:,1]-sorted_dist[:,0]
        role_report["archetypes"]=label_summary(z,labels,spec,centers)
        for j,s in enumerate(role_report["archetypes"]):
            s["distinct_player_ids"]=int(len(np.unique(ids[labels==j])))
        role_model.update(selected_k=chosen["k"],cluster_centers_weighted=centers.tolist())
    profiles=[]
    for i,p in enumerate(cohort):
        profiles.append({**p.metadata(),"pc1":float(pca.scores[i,0]),"pc2":float(pca.scores[i,1]),
                         "cluster":int(labels[i])+1 if labels is not None else None,
                         "cluster_margin":float(margins[i]) if margins is not None else None,
                         "heldout_assignment_agreement":float(hits[i]/tries[i]) if tries is not None and tries[i] else None,
                         "heldout_predictions":int(tries[i]) if tries is not None else 0})
    # Computational checks independent of gate outcomes (failed clustering is valid evidence).
    checks={
        "weighted_distance_matches_knn":all(math.isclose(float(np.linalg.norm(x[i]-x[j])**2),
            squared_distance(cohort[i],cohort[j],spec),abs_tol=1e-10,rel_tol=1e-10)
            for i,j in combinations(range(len(x)),2)),
        "orthonormal_pca_axes":bool(np.allclose(pca.components @ pca.components.T,np.eye(len(pca.components)),atol=1e-10)),
        "pca_variance_reconciles":bool(np.isclose(pca.variance_ratio.sum(),1,atol=1e-10)),
        "full_pca_reconstruction":bool(np.allclose(pca.scores @ pca.components + pca.center,x,atol=1e-10)),
        "projection_does_not_expand_distances":bool(np.all(pair_distances(pca.scores[:,:2])<=pair_distances(x)+1e-10)),
        "resamples_preserve_whole_identities":all(all(len(set(mask[ids==pid]))==1 for pid in np.unique(ids)) for mask in masks),
        "cluster_selection_respects_gates":chosen is None or (chosen["accepted"] and not chosen["reasons"]),
        "cluster_labels_nearest_centroids":labels is None or bool(np.allclose(np.linalg.norm(x-centers[labels],axis=1),np.min(np.linalg.norm(x[:,None,:]-centers[None,:,:],axis=2),axis=1),atol=1e-10)),
        "pca_diagnostic_bounds":0<=diagnostic["variance_2d"]<=1 and 0<=diagnostic["distinct_top5_recall_mean"]<=1 and 0<=diagnostic["subspace_overlap_median"]<=1,
        "cluster_counts_reconcile":labels is None or sum(s["profiles"] for s in role_report["archetypes"])==len(x),
        "unaccepted_role_has_no_labels":chosen is not None or all(p["cluster"] is None for p in profiles),
        "bounded_heldout_agreement":all(p["heldout_assignment_agreement"] is None or 0<=p["heldout_assignment_agreement"]<=1 for p in profiles),
        "finite_projection":all(math.isfinite(p["pc1"]) and math.isfinite(p["pc2"]) for p in profiles),
    }
    return role_report,role_model,profiles,checks


def build(engine):
    roles={}; models={}; profiles=[]; all_checks={}
    # Limit numeric thread pools for deterministic, fast small-cohort fits.
    with threadpool_limits(limits=1):
        for i,(role,cohort) in enumerate(sorted(engine.by_role.items())):
            report,model,rows,checks=analyze_role(cohort,engine.specs[role],i)
            roles[role]=report; models[role]=model; profiles.extend(rows)
            all_checks[role]=checks
    global_checks={
        "profile_population_reconciles":len(profiles)==len(engine.profiles),
        "roles_reconcile":set(roles)==set(engine.specs),
        "identity_population_reconciles":len({p["player_id"] for p in profiles})==len({p.key.player_id for p in engine.profiles}),
    }
    checks=[v for c in all_checks.values() for v in c.values()]+list(global_checks.values())
    report={"version":VERSION,"source_revision":REVISION,
            "scope":"Computational and internal stability evidence only; not validated tactical roles or predictions.",
            "phase2_artifact_hashes":dict(engine.source_hashes),
            "dependencies":{"numpy":np.__version__,"scipy":scipy.__version__,"scikit-learn":sklearn.__version__,"joblib":joblib.__version__,"threadpoolctl":threadpoolctl.__version__},
            "policy":{"seed":SEED,"resamples":RESAMPLES,"identity_sample_fraction":SAMPLE_FRACTION,
                      "min_role_identities":MIN_IDENTITIES,"candidate_k":list(K_VALUES),"n_init":N_INIT,
                      "min_cluster_identities":MIN_CLUSTER_IDENTITIES,"min_cluster_profile_fraction":MIN_CLUSTER_FRACTION,
                      "min_silhouette":MIN_SILHOUETTE,"min_median_ari":MIN_MEDIAN_ARI,
                      "min_p10_ari":MIN_P10_ARI,"min_valid_fraction":MIN_VALID_FRACTION},
            "profiles":len(profiles),"distinct_player_ids":len({p["player_id"] for p in profiles}),
            "accepted_roles":sum(r["selected_k"] is not None for r in roles.values()),
            "archetypes":sum(r["selected_k"] or 0 for r in roles.values()),
            "role_checks":all_checks,"global_checks":global_checks,"passed_checks":sum(checks),"total_checks":len(checks),
            "status":"PASS" if all(checks) else "FAIL","roles":roles}
    return report,models,profiles


def write_outputs(out,report,models,profiles):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    (out/"role_models.json").write_text(json.dumps({"version":VERSION,"source_revision":REVISION,
        "phase2_artifact_hashes":report["phase2_artifact_hashes"],"roles":models},
        indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    fields=list(profiles[0])
    with (out/"profile_projection.csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader(); writer.writerows(profiles)
    report["private_artifact_hashes"]={f:digest(out/f) for f in ("role_models.json","profile_projection.csv")}
    (out/"archetype_audit.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase2",type=Path,default=Path("output/phase2"))
    parser.add_argument("--out",type=Path,default=Path("output/phase4"))
    args=parser.parse_args()
    report,models,profiles=build(SimilarityEngine.load(args.phase2))
    if report["status"]!="PASS":
        parser.exit(1,"Phase 4 computational gate failed; no profile output written.\n")
    write_outputs(args.out,report,models,profiles)
    print(f'{report["passed_checks"]}/{report["total_checks"]} checks; {report["accepted_roles"]} roles, {report["archetypes"]} exploratory archetypes')
    for role,r in report["roles"].items():
        print(f'{role}: PCA {r["pca"]["variance_2d"]:.1%}; {r["cluster_status"]}; k={r["selected_k"]}')


if __name__=="__main__":
    main()
