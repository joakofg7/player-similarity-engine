import os
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pse.case_review import render
from pse.features import METRICS
from pse.similarity import Feature, Profile, ProfileKey, RoleSpec
from pse.source import digest
from pse.validation import (
    Vector, aggregate, build, compare, frozen_vector, load_inputs,
    omission_variants, ranking, reweight, tournament_transfer, write_outputs,
)


def match(mid,seconds,open_passes,long_passes):
    r={m:0 for m in METRICS}
    r.update(tournament="world-cup",team_id=1,player_id=1,role="DM",match_id=mid,
             exposure_seconds=seconds,open_passes=open_passes,long_passes=long_passes,
             passes=open_passes,actions=open_passes)
    return r


def vector(pid,z,part="world-cup",role="DM"):
    return Vector(ProfileKey(part,1,pid,role),tuple(z))


class ValidationTests(unittest.TestCase):
    def test_aggregate_counts_before_rates(self):
        rows=[match(1,3600,10,5),match(2,5400,40,4)]
        a=aggregate(rows)
        self.assertEqual(a["minutes"],150)
        self.assertEqual(a["open_passes_per90"],30)
        self.assertEqual(a["long_passes"],9)
        spec=RoleSpec("DM",(Feature("long_pass_share","distribution",1,"share",0,1,0,1),),1)
        self.assertAlmostEqual(frozen_vector(a,spec).z[0],.18)

    def test_duplicate_and_mixed_matches_rejected(self):
        one=match(1,5400,20,5)
        with self.assertRaises(ValueError):aggregate([one,one])
        with self.assertRaises(ValueError):aggregate([one,{**one,"match_id":2,"player_id":2}])
        with self.assertRaises(ValueError):aggregate([{**one,"exposure_seconds":0}])

    def test_missing_share_and_exposure(self):
        spec=RoleSpec("DM",(Feature("long_pass_share","distribution",1,"share",0,1,0,1),),1)
        rows=[match(1,5400,30,6),match(2,5400,5,1),match(3,5400,5,1)]
        p=Profile(profile_key_for(rows[0]),"Player","Team",270,3,(.2,),(.2,))
        trials=omission_variants(p,rows,spec)
        self.assertEqual([r["reason"] for r in trials],["missing_selected_share","valid","valid"])
        self.assertTrue(all(not r["strict_eligible_exposure"] for r in trials))
        rows[0]["exposure_seconds"]=4200
        self.assertIn("reduced_exposure",[r["reason"] for r in omission_variants(p,rows,spec)])

    def test_exact_identity_exclusion_and_ties(self):
        q=vector(1,[0,0])
        candidates=[q,vector(1,[0,0],"euro-2024"),vector(2,[1,0]),vector(2,[.5,0],"euro-2024"),vector(3,[0,.5])]
        ranks=ranking(q,candidates,[.5,.5])
        self.assertEqual([k.player_id for k,d in ranks],[2,3])
        self.assertEqual(ranks[0][0].tournament,"euro-2024")
        self.assertAlmostEqual(ranks[0][1],math.sqrt(.125))
        self.assertEqual(ranking(q,candidates,[.5,.5],True)[0][0].player_id,1)
        with self.assertRaises(ValueError):ranking(q,[vector(4,[0,0],role="CB")],[.5,.5])

    def test_comparison_requires_same_identities(self):
        a=[(vector(i,[0]).key,0.) for i in range(2,8)]
        b=a[1:]+a[:1]
        m=compare(a,b)
        self.assertEqual(m["top5_overlap"],.8)
        self.assertEqual(m["top1_retained"],0)
        self.assertEqual(m["baseline_top1_in_top5"],0)
        with self.assertRaises(ValueError):compare(a,b[:-1])

    def test_group_reweighting_renormalizes(self):
        spec=RoleSpec("DM",tuple(Feature(str(i),g,w,"log1p",0,10,0,1) for i,(g,w) in enumerate((("a",.25),("a",.25),("b",.5)))),1)
        self.assertEqual(reweight(spec,"a",0),[0,0,1])
        self.assertAlmostEqual(sum(reweight(spec,"a",1.5)),1)
        self.assertAlmostEqual(sum(reweight(spec,"a",.5)[:2]),1/3)

    def test_transfer_never_fits_on_target_tournament(self):
        rows={}
        for t in ("world-cup","euro-2024"):
            for pid in range(1,12):
                k=ProfileKey(t,1,pid,"DM")
                rows[k]={**k.as_dict(),"open_passes_per90":pid}
        fits=[]
        def fit(role,train):
            fits.append({r["tournament"] for r in train})
            feature={"name":"open_passes_per90","group":"distribution","weight":1.,"transform":"log1p",
                     "clip_low":0.,"clip_high":10.,"center":0.,"scale_iqr":1.}
            return {"role":role,"features":[feature]},{}
        with patch("pse.validation.role_fit",side_effect=fit):
            report,private=tournament_transfer(rows)
        self.assertEqual(fits,[{"euro-2024"},{"world-cup"}])
        self.assertEqual(len(private),22)
        self.assertTrue(all(v["rank"]==1 for v in private))
        self.assertTrue(all(r["train_tournament"]!=r["test_tournament"] for r in report))


def profile_key_for(row):
    return ProfileKey(row["tournament"],row["team_id"],row["player_id"],row["role"])


@unittest.skipUnless(os.environ.get("PSE_PHASE1") and os.environ.get("PSE_PHASE2"),"Set PSE_PHASE1 and PSE_PHASE2 to validated builds")
class RealValidationTests(unittest.TestCase):
    def test_real_gate_reproducibility_and_case_review(self):
        phase1=Path(os.environ["PSE_PHASE1"]);phase2=Path(os.environ["PSE_PHASE2"])
        result=build(*load_inputs(phase1,phase2))
        audit=result[0]
        self.assertEqual(audit["status"],"PASS")
        self.assertEqual(audit["profiles"],305)
        self.assertEqual(audit["omission_attempts"],1324)
        self.assertEqual(audit["omission_outcomes"]["valid"],1305)
        self.assertEqual(audit["cross_tournament"]["evaluated_directional_queries"],58)
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            write_outputs(a,result);write_outputs(b,build(*load_inputs(phase1,phase2)))
            for name in ("validation_audit.json","profile_stability.csv","neighbor_omission_support.csv","match_omission_trials.csv","cross_tournament_identity_trials.csv"):
                self.assertEqual(digest(Path(a)/name),digest(Path(b)/name))
            case=render(phase2,a,["6765:euro-2024:DM"],Path(a)/"case.md")
            self.assertIn("Çalhanoğlu",case.read_text())
            self.assertIn("Revisión de vídeo pendiente",case.read_text())
            path=Path(a)/"neighbor_omission_support.csv"
            path.write_text(path.read_text()+"\n")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                render(phase2,a,["6765:euro-2024:DM"],Path(a)/"invalid.md")
