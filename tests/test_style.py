import math
import unittest

from pse.style import (
    ROLE_GROUPS, PERFORMANCE, SHARES, quantile, ranks, spearman,
    feature_value, fit_feature, apply_scaler, role_fit, transform_row,
)


def cohort(role,n=40):
    """Deterministic synthetic reference; no real players."""
    fields={f for fs in ROLE_GROUPS[role].values() for f in fs}
    data=[]
    for i in range(n):
        row={"role":role,"player_id":i,"tournament":"world-cup" if i<n//2 else "euro-2024"}
        for j,f in enumerate(sorted(fields)):
            if f not in SHARES:
                row[f]=float((i*(j+3)+j*j)%41)+1
        row.update(open_passes=100+i,long_passes=(i*7)%40,crosses=(i*11)%25,
                   carries=80+i,progressive_carries=(i*3)%40)
        row.update({f:None if f.endswith("_pct") else i/10 for f in PERFORMANCE})
        data.append(row)
    return data


class StatisticsTests(unittest.TestCase):
    def test_linear_quantiles(self):
        self.assertEqual(quantile([30,0,20,10],.25),7.5)
        self.assertAlmostEqual(quantile([30,0,20,10],.95),28.5)
        with self.assertRaises(ValueError):
            quantile([], .5)

    def test_spearman_ties_and_inverse(self):
        self.assertEqual(ranks([2,4,2,1]),[2.5,4,2.5,1])
        self.assertAlmostEqual(spearman([1,1,2,3],[3,3,2,1]),-1)
        self.assertIsNone(spearman([1,1,1],[1,2,3]))

    def test_share_denominators(self):
        self.assertIsNone(feature_value({"long_passes":2,"open_passes":19},"long_pass_share"))
        self.assertEqual(feature_value({"long_passes":2,"open_passes":20},"long_pass_share"),.1)
        with self.assertRaises(ValueError):
            feature_value({"long_passes":21,"open_passes":20},"long_pass_share")

    def test_missing_and_constant_are_not_imputed(self):
        self.assertEqual(fit_feature("foo_per90",[1.,2.,3.,4.,None])[1]["reason"],"incomplete_coverage")
        self.assertEqual(fit_feature("foo_per90",[0.]*30)[1]["reason"],"low_variation")
        self.assertEqual(fit_feature("foo_per90",[0.]*23+list(range(1,8)))[1]["reason"],"zero_iqr")

    def test_robust_scaler_and_clipping(self):
        x=list(range(1,31))+[1000]
        scaler,diag=fit_feature("foo_per90",x)
        z=[apply_scaler(v,scaler) for v in x]
        self.assertAlmostEqual(quantile(z,.5),0)
        self.assertAlmostEqual(quantile(z,.75)-quantile(z,.25),1)
        self.assertEqual(apply_scaler(1e8,scaler),z[-1])
        self.assertGreater(diag["clipped_high"],0)

    def test_share_uses_identity_transform(self):
        scaler,_=fit_feature("cross_share",[i/20 for i in range(20)])
        self.assertEqual(scaler["transform"],"share")
        with self.assertRaises(ValueError):
            apply_scaler(1.1,scaler)


class RoleTests(unittest.TestCase):
    def test_role_selection_removes_redundant_features(self):
        rows=cohort("CB")
        for r in rows:
            r["carries_per90"]=2*r["open_passes_per90"]
        spec,audit=role_fit("CB",rows)
        self.assertIn("open_passes_per90",audit["selected_features"])
        self.assertNotIn("carries_per90",audit["selected_features"])
        self.assertEqual(audit["candidate_stats"]["carries_per90"]["reason"],"correlated")
        self.assertAlmostEqual(audit["candidate_stats"]["carries_per90"]["spearman_rho"],1)
        self.assertLess(audit["max_selected_abs_rho"],.85)

    def test_performance_context_never_changes_fit(self):
        rows=cohort("ST")
        spec,audit=role_fit("ST",rows)
        for r in rows:
            for f in PERFORMANCE:
                r[f]=99999
        self.assertEqual((spec,audit),role_fit("ST",rows))

    def test_frozen_transform_and_role_guard(self):
        rows=cohort("FB")
        spec,audit=role_fit("FB",rows)
        all_features=[transform_row(r,spec) for r in rows]
        filtered=[i for i,r in enumerate(rows) if r["tournament"]=="euro-2024"]
        self.assertEqual([all_features[i] for i in filtered],[transform_row(rows[i],spec) for i in filtered])
        self.assertAlmostEqual(sum(f["weight"] for f in spec["features"]),1.)
        with self.assertRaises(ValueError):
            transform_row({**rows[0],"role":"CB"},spec)

    def test_undersized_and_missing_selected_rejected(self):
        with self.assertRaises(ValueError):
            role_fit("CM",cohort("CM",9))
        rows=cohort("CB")
        spec,_=role_fit("CB",rows)
        f=spec["features"][0]["name"]
        self.assertNotIn(f,SHARES)
        rows[0][f]=""
        with self.assertRaisesRegex(ValueError,"missing"):
            transform_row(rows[0],spec)

    def test_small_sample_feature_cap(self):
        spec,a=role_fit("CM",cohort("CM",16))
        self.assertLessEqual(len(spec["features"]),4)
        self.assertGreaterEqual(len(a["groups_retained"]),3)


if __name__=="__main__":
    unittest.main()
