"""Role-specific feature selection and a frozen, robust style representation."""
from __future__ import annotations

from collections import Counter
import math
from statistics import median

# A priori eligible style candidates. Choices are role-specific; priority is
# explicit, not tuned using player names, goals, labels, or desired neighbours.
ROLE_GROUPS = {
    "CB": {
        "distribution": ("open_passes_per90", "long_pass_share", "long_passes_per90"),
        "defending": ("clearances_per90", "interceptions_per90", "blocks_per90", "tackles_per90", "recoveries_per90", "pressures_per90"),
        "progression": ("progressive_passes_per90", "final_third_passes_per90"),
        "carrying": ("carries_per90", "progressive_carry_share", "progressive_carries_per90"),
    },
    "FB": {
        "progression": ("progressive_passes_per90", "final_third_passes_per90"),
        "wide_creation": ("cross_share", "crosses_per90", "shot_assists_per90", "box_entry_passes_per90"),
        "defending": ("tackles_per90", "interceptions_per90", "recoveries_per90", "pressures_per90", "clearances_per90"),
        "carrying": ("progressive_carries_per90", "dribbles_per90", "carries_per90", "box_entry_carries_per90"),
        "distribution": ("open_passes_per90", "long_pass_share"),
    },
    "DM": {
        "distribution": ("open_passes_per90", "long_pass_share", "long_passes_per90"),
        "defending": ("recoveries_per90", "interceptions_per90", "tackles_per90", "pressures_per90", "blocks_per90"),
        "progression": ("progressive_passes_per90", "final_third_passes_per90"),
        "carrying": ("carries_per90", "progressive_carry_share", "progressive_carries_per90"),
    },
    "CM": {
        "distribution": ("open_passes_per90", "long_pass_share"),
        "progression": ("progressive_passes_per90", "final_third_passes_per90"),
        "carrying": ("progressive_carries_per90", "carries_per90", "dribbles_per90"),
        "defending": ("pressures_per90", "recoveries_per90", "tackles_per90", "interceptions_per90"),
        "creation": ("shot_assists_per90", "box_entry_passes_per90"),
    },
    "W": {
        "carrying": ("dribbles_per90", "progressive_carries_per90", "box_entry_carries_per90", "carries_per90"),
        "creation": ("cross_share", "shot_assists_per90", "crosses_per90", "box_entry_passes_per90"),
        "shooting": ("nonpenalty_shots_per90",),
        "pressing": ("pressures_per90", "recoveries_per90", "tackles_per90"),
        "distribution": ("open_passes_per90", "progressive_passes_per90"),
    },
    "ST": {
        "shooting": ("nonpenalty_shots_per90",),
        "link_play": ("open_passes_per90", "progressive_passes_per90"),
        "carrying": ("box_entry_carries_per90", "dribbles_per90", "carries_per90", "progressive_carries_per90"),
        "pressing": ("pressures_per90", "recoveries_per90", "tackles_per90"),
        "creation": ("shot_assists_per90", "box_entry_passes_per90", "crosses_per90"),
    },
}
PERFORMANCE = ("nonpenalty_xg_per90", "nonpenalty_goals_per90",
               "pass_completion_pct", "open_pass_completion_pct", "dribble_completion_pct",
               "dispossessed_per90", "miscontrols_per90")
# Attempt / opportunity proportions from SUMMED counts, never game-average rates.
SHARES = {
    "long_pass_share": ("long_passes", "open_passes", 20),
    "cross_share": ("crosses", "open_passes", 20),
    "progressive_carry_share": ("progressive_carries", "carries", 10),
}
CLIP_LOW, CLIP_HIGH = 0.05, 0.95
CORRELATION_LIMIT = 0.85
MIN_UNIQUE = 4
MAX_TIE_SHARE = 0.80
MAX_GROUP_FEATURES = 2


def quantile(values, q):
    """Linear interpolation (Hyndman–Fan type 7), with no dependencies."""
    ordered = sorted(values)
    if not ordered or not 0 <= q <= 1:
        raise ValueError("Invalid quantile input")
    index = (len(ordered)-1)*q
    a = int(index)
    return ordered[a] + (ordered[min(a+1, len(ordered)-1)]-ordered[a])*(index-a)


def ranks(values):
    """Midranks for ties, in input order."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0]*len(values)
    i = 0
    while i < len(order):
        j = i+1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        average = (i+1+j)/2
        for k in order[i:j]:
            result[k] = average
        i = j
    return result


def spearman(a,b):
    if len(a)!=len(b) or len(a)<2:
        raise ValueError("Correlation requires aligned pairs")
    x,y=ranks(a),ranks(b)
    mx,my=math.fsum(x)/len(x),math.fsum(y)/len(y)
    dx,dy=[v-mx for v in x],[v-my for v in y]
    denominator=math.sqrt(math.fsum(v*v for v in dx)*math.fsum(v*v for v in dy))
    if denominator==0:
        return None
    return min(1.,max(-1.,math.fsum(i*j for i,j in zip(dx,dy))/denominator))


def numeric(value):
    if value is None or value=="":
        return None
    result=float(value)
    if not math.isfinite(result) or result<0:
        raise ValueError("Non-finite or negative feature")
    return result


def feature_value(row,key):
    if key in SHARES:
        num,den,minimum=SHARES[key]
        a,b=numeric(row[num]),numeric(row[den])
        if a is None or b is None:
            return None
        if a>b+1e-8:
            raise ValueError(f"Invalid numerator for {key}")
        return a/b if b>=minimum else None
    return numeric(row[key])


def transformed(value,kind):
    if not math.isfinite(value) or value<0:
        raise ValueError("Invalid style value")
    if kind=="log1p":
        return math.log1p(value)
    if kind=="share" and value<=1:
        return value
    raise ValueError("Invalid share/transform")


def fit_feature(name, values):
    n=len(values)
    present=[v for v in values if v is not None]
    d={"n":n,"observed":len(present),"missing":n-len(present)}
    if not present:
        return None,{**d,"reason":"no_observations"}
    d.update({"distinct":len(set(present)),"zero_share":present.count(0)/len(present),
              "max_tie_share":max(Counter(present).values())/len(present),
              "raw_median":median(present),"raw_q1":quantile(present,.25),"raw_q3":quantile(present,.75)})
    # Complete-coverage policy for this small pilot. Retain all eligible
    # profiles, rather than invent values or discard profiles with low counts.
    if len(present)!=n:
        return None,{**d,"reason":"incomplete_coverage"}
    if d["distinct"]<MIN_UNIQUE or d["max_tie_share"]>MAX_TIE_SHARE:
        return None,{**d,"reason":"low_variation"}
    kind="share" if name in SHARES else "log1p"
    x=[transformed(v,kind) for v in present]
    lo,hi=quantile(x,CLIP_LOW),quantile(x,CLIP_HIGH)
    clipped=[min(max(v,lo),hi) for v in x]
    center=median(clipped)
    scale=quantile(clipped,.75)-quantile(clipped,.25)
    if scale<=1e-12:
        return None,{**d,"reason":"zero_iqr"}
    scaler={"transform":kind,"clip_low":lo,"clip_high":hi,"center":center,"scale_iqr":scale}
    d.update({"clipped_low":sum(v<lo for v in x),"clipped_high":sum(v>hi for v in x),"reason":"candidate"})
    return scaler,d


def apply_scaler(value, scaler):
    x=transformed(value,scaler["transform"])
    return (min(max(x,scaler["clip_low"]),scaler["clip_high"])-scaler["center"])/scaler["scale_iqr"]


def role_fit(role, rows):
    """Unsupervised reference fit. First give each block one feature, then
    add second features in the same declared priority, subject to redundancy.
    """
    if role not in ROLE_GROUPS or len(rows)<10:
        raise ValueError("Unsupported role or undersized reference cohort")
    if any(row["role"]!=role for row in rows):
        raise ValueError("Mixed role cohort")
    groups=ROLE_GROUPS[role]
    candidates=[f for fs in groups.values() for f in fs]
    if len(set(candidates))!=len(candidates) or set(candidates)&set(PERFORMANCE):
        raise ValueError("Feature definitions overlap")
    values={f:[feature_value(row,f) for row in rows] for f in candidates}
    scalers,stats={},{}
    for f in candidates:
        scaler,diag=fit_feature(f,values[f])
        stats[f]=diag
        if scaler is not None:
            scalers[f]=scaler
    corr={}
    for i,f in enumerate(scalers):
        for g in list(scalers)[:i]:
            rho=spearman(values[f],values[g])
            if rho is None:
                raise ValueError("Undefined correlation for nonconstant candidates")
            corr[f,g]=corr[g,f]=rho
    selected=[]
    by_group={}
    limit=min(8,max(4,len(rows)//4)) # explicit complexity heuristic; not validated
    for _ in range(MAX_GROUP_FEATURES):
        for group,fs in groups.items():
            if len(selected)>=limit:
                break
            for f in fs:
                if f in selected or f not in scalers:
                    continue
                correlated=[(g,corr[f,g]) for g in selected if abs(corr[f,g])>=CORRELATION_LIMIT]
                if correlated:
                    blocker=max(correlated,key=lambda item:abs(item[1]))
                    stats[f].update(reason="correlated",correlated_with=blocker[0],spearman_rho=blocker[1])
                    continue
                stats[f]["reason"]="selected"
                selected.append(f)
                by_group.setdefault(group,[]).append(f)
                break
    if len(by_group)<3 or len(selected)<3:
        raise ValueError(f"{role}: fewer than three independent feature blocks")
    for f in candidates:
        if stats[f]["reason"]=="candidate":
            # A candidate may never have been visited because the dimensional
            # cap was reached; still audit any redundancy with selected terms.
            blocked=[(g,corr[f,g]) for g in selected if abs(corr[f,g])>=CORRELATION_LIMIT]
            if blocked:
                g,rho=max(blocked,key=lambda item:abs(item[1]))
                stats[f].update(reason="correlated",correlated_with=g,spearman_rho=rho)
            else:
                stats[f]["reason"]="priority_or_cap"
    feature_group={f:g for g,fs in by_group.items() for f in fs}
    weights={f:1/(len(by_group)*len(by_group[feature_group[f]])) for f in selected}
    specs=[{"name":f,"group":feature_group[f],"weight":weights[f],**scalers[f]} for f in selected]
    # Diagnostic shifts between the two historical tournament partitions. Not
    # a fitted competition-strength adjustment or a test of statistical significance.
    partitions=sorted({r["tournament"] for r in rows})
    counts=Counter(r["tournament"] for r in rows)
    shifts={}
    for f in selected:
        z=[apply_scaler(v,scalers[f]) for v in values[f]]
        medians={p:median([v for r,v in zip(rows,z) if r["tournament"]==p])
                 for p in partitions if counts[p]>=5}
        shifts[f]={"partition_medians_z":medians,"spread":max(medians.values())-min(medians.values()) if len(medians)>1 else None}
    pairs=[{"feature_a":f,"feature_b":g,"rho":rho} for (f,g),rho in sorted(corr.items()) if f<g]
    spec={"role":role,"reference_profiles":len(rows),"reference_player_ids":len({r["player_id"] for r in rows}),
          "partitions":dict(sorted(counts.items())),"features":specs}
    audit={"n":len(rows),"feature_cap":limit,"groups_retained":list(by_group),
           "groups_not_retained":[g for g in groups if g not in by_group],
           "candidate_stats":stats,"correlations":pairs,
           "selected_features":selected,"selected_groups":by_group,
           "max_selected_abs_rho":max(abs(corr[f,g]) for i,f in enumerate(selected) for g in selected[:i]),
           "tournament_shift":shifts}
    return spec,audit


def transform_row(row,spec):
    if row["role"]!=spec["role"]:
        raise ValueError("Role mismatch")
    raw=[feature_value(row,f["name"]) for f in spec["features"]]
    if any(v is None for v in raw):
        raise ValueError("Selected feature missing at transform time. Do not silently impute.")
    return raw,[apply_scaler(v,s) for v,s in zip(raw,spec["features"])]
