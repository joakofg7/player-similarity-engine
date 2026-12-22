"""Synthetic and opt-in historical Phase 4 tests."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

HAS_DEPS=all(importlib.util.find_spec(m) is not None for m in ("numpy","scipy","sklearn","threadpoolctl"))
if HAS_DEPS:
    import numpy as np
    from threadpoolctl import threadpool_limits
    from pse.archetypes import (
        RESAMPLES, align_on_training, best_distinct, evaluate_k, fit_pca,
        identity_samples, select_candidate, build, write_outputs, weighted_matrix,
    )
    from pse.similarity import SimilarityEngine, Feature, Profile, ProfileKey, RoleSpec
    from pse.source import digest
    from pse.pca_view import render


@unittest.skipUnless(HAS_DEPS,"Install requirements-phase4.txt for PCA and clustering")
class ArchetypeTests(unittest.TestCase):
    def test_pca_exact_rank_two_and_axis_orientation(self):
        x=np.array([[-3,1,0],[-1,-1,0],[1,-1,0],[3,1,0]],dtype=float)
        p=fit_pca(x)
        np.testing.assert_allclose(p.scores@p.components+p.center,x,atol=1e-12)
        np.testing.assert_allclose(p.components@p.components.T,np.eye(3),atol=1e-12)
        self.assertAlmostEqual(sum(p.variance_ratio[:2]),1)
        self.assertTrue(all(c[np.argmax(abs(c))]>=0 for c in p.components))

    def test_invalid_pca(self):
        for a in ([[1,2],[1,2]],[[1,2],[1,float("nan")]],[[1,2]]):
            with self.assertRaises(ValueError):
                fit_pca(a)

    def test_weighting_matches_distance(self):
        spec=RoleSpec("DM",(Feature("a","g",.2,"log1p",0,10,0,1),
                            Feature("b","h",.8,"log1p",0,10,0,1)),2)
        p=[Profile(ProfileKey("world-cup",1,i,"DM"),str(i),"Team",300,3,(1.,2.),v)
           for i,v in enumerate(((0.,0.),(2.,3.)),1)]
        _,_,x=weighted_matrix(p,spec)
        self.assertAlmostEqual(np.sum((x[0]-x[1])**2),.2*4+.8*9)

    def test_identity_sampling_never_splits_repeat_players(self):
        ids=np.array([1,1,2,3,3,4,5,6,7,8,9,10])
        a=identity_samples(ids,0); b=identity_samples(ids,0)
        self.assertEqual(len(a),RESAMPLES)
        for mask,again in zip(a,b):
            np.testing.assert_equal(mask,again)
            self.assertEqual(len(set(ids[mask])),8)
            self.assertFalse(set(ids[mask])&set(ids[~mask]))

    def test_alignment_only_on_training(self):
        base=np.array([0,0,1,1,1])
        swapped=np.array([1,1,0,0,1])
        train=np.array([True,True,True,True,False])
        np.testing.assert_equal(align_on_training(base,swapped,train,2),[0,0,1,1,0])

    def test_neighbor_recall_deduplicates_identity(self):
        d=np.array([[0,0.1,0.2,0.3,1],[0.1,0,0.2,0.3,1],
                    [0.2,0.2,0,0.2,1],[0.3,0.3,0.2,0,1],[1,1,1,1,0]])
        self.assertEqual(best_distinct(d,[1,1,2,2,3],0,2),{2,3})

    def test_clear_synthetic_clusters_pass_and_holdout_measured(self):
        rng=np.random.default_rng(42)
        x=np.vstack([rng.normal(-3,.15,(20,3)),rng.normal(3,.15,(20,3))])
        ids=np.arange(len(x))
        with threadpool_limits(limits=1):
            result,model=evaluate_k(x,ids,identity_samples(ids,0),2,0)
        self.assertTrue(result["accepted"],result)
        self.assertGreater(result["silhouette"],.9)
        self.assertAlmostEqual(result["median_resample_ari"],1)
        self.assertAlmostEqual(result["heldout_profile_agreement"],1)
        labels,centers,hits,tries=model
        self.assertEqual(set(labels),{0,1})
        self.assertTrue(np.all(hits==tries))

    def test_reject_tiny_cluster_and_do_not_force_selection(self):
        rng=np.random.default_rng(11)
        x=np.vstack([rng.normal(0,.1,(28,3)),rng.normal(8,.1,(2,3))])
        ids=np.arange(len(x))
        with threadpool_limits(limits=1):
            result,_=evaluate_k(x,ids,identity_samples(ids,0),2,0)
        self.assertFalse(result["accepted"])
        self.assertIn("minimum_distinct_identities_per_cluster",result["reasons"])
        self.assertIsNone(select_candidate([result]))

    def test_selection_prioritizes_silhouette_then_stability(self):
        rows=[{"accepted":False,"k":2,"silhouette":.99,"median_resample_ari":.99},
              {"accepted":True,"k":3,"silhouette":.33,"median_resample_ari":.8},
              {"accepted":True,"k":4,"silhouette":.33,"median_resample_ari":.9}]
        self.assertEqual(select_candidate(rows)["k"],4)


@unittest.skipUnless(HAS_DEPS and os.environ.get("PSE_PHASE2"),"Set PSE_PHASE2 and install Phase 4 dependencies")
class RealArchetypeTests(unittest.TestCase):
    def test_real_population_output_and_reproducibility(self):
        engine=SimilarityEngine.load(Path(os.environ["PSE_PHASE2"]))
        report,models,profiles=build(engine)
        self.assertEqual(report["status"],"PASS")
        self.assertEqual(report["profiles"],305)
        self.assertEqual(report["distinct_player_ids"],272)
        self.assertEqual(report["roles"]["CM"]["cluster_status"],"insufficient_identities")
        self.assertEqual(len(report["roles"]),6)
        self.assertEqual(sum(len(r["candidate_evaluations"]) for r in report["roles"].values()),20)
        self.assertTrue(all(p["cluster"] is None for p in profiles if report["roles"][p["role"]]["selected_k"] is None))
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            write_outputs(a,report,models,profiles)
            report2,models2,profiles2=build(engine)
            write_outputs(b,report2,models2,profiles2)
            for name in ("archetype_audit.json","role_models.json","profile_projection.csv"):
                self.assertEqual(digest(Path(a)/name),digest(Path(b)/name))
            self.assertEqual(json.loads((Path(a)/"archetype_audit.json").read_text())["status"],"PASS")
            html=render(a,Path(a)/"pca.html")
            self.assertIn('id="data"',html.read_text())
            self.assertIn("Rodrigo Hernández Cascante",html.read_text())
            self.assertNotIn("__PSE_DATA__",html.read_text())
            projection=Path(a)/"profile_projection.csv"
            projection.write_text(projection.read_text()+"\n")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                render(a,Path(a)/"invalid.html")
