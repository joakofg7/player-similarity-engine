import csv
import math
from pathlib import Path
import tempfile
import unittest

from pse.similarity import (
    CandidateFilters, Feature, Profile, ProfileKey, RoleSpec, SimilarityEngine,
    closeness_percentile, export_csv, squared_distance,
)


def profile(pid, tournament, z, *, role="DM", team_id=1, minutes=450, name=None):
    k=ProfileKey(tournament,team_id,pid,role)
    return Profile(k,name or f"Player {pid}","Team",minutes,4,
                   tuple(math.expm1(x) for x in z),tuple(z))


class SimilarityTests(unittest.TestCase):
    def setUp(self):
        features=tuple(Feature(n,g,1/3,"log1p",0,10,0,1)
                       for n,g in zip(("passes","carries","pressures"),("distribution","carrying","defence")))
        self.q=profile(1,"euro-2024",(0,0,0),name="Álvaro")
        self.same=profile(1,"world-cup",(0,0,0))
        self.a=profile(2,"euro-2024",(1,0,0),minutes=300)
        self.a2=profile(2,"world-cup",(2,0,0),minutes=500)
        self.b=profile(3,"euro-2024",(0,1,0),minutes=550)
        self.c=profile(4,"world-cup",(2,2,2))
        self.other=profile(5,"euro-2024",(0,0,0),role="CB")
        self.other2=profile(6,"world-cup",(0,1,0),role="CB")
        self.profiles=[self.q,self.same,self.a,self.a2,self.b,self.c,self.other,self.other2]
        self.specs={"DM":RoleSpec("DM",features,6),"CB":RoleSpec("CB",features,2)}
        self.engine=SimilarityEngine(self.specs,self.profiles)

    def test_known_distance_and_tie(self):
        result=self.engine.neighbors(self.q.key,20)
        rows=result["neighbors"]
        self.assertEqual([x["profile"]["player_id"] for x in rows],[2,3,4])
        self.assertAlmostEqual(rows[0]["distance"],math.sqrt(1/3))
        self.assertAlmostEqual(rows[2]["distance"],2)
        self.assertEqual(result["available_profiles"],4)
        self.assertEqual(result["available_distinct_players"],3)

    def test_exclude_same_identity_and_other_role(self):
        rows=self.engine.neighbors(self.q.key,10,CandidateFilters(distinct_players=False))["neighbors"]
        self.assertEqual([x["profile"]["player_id"] for x in rows],[2,3,2,4])
        self.assertTrue(all(x["profile"]["role"]=="DM" for x in rows))
        with self.assertRaises(ValueError):
            squared_distance(self.q,self.other,self.specs["DM"])

    def test_filter_before_dedup_and_score_stable(self):
        all_rows=self.engine.neighbors(self.q.key,20,CandidateFilters(distinct_players=False))["neighbors"]
        filtered=self.engine.neighbors(self.q.key,20,CandidateFilters(min_minutes=450))
        self.assertEqual([x["profile"]["player_id"] for x in filtered["neighbors"]],[3,2,4])
        second=filtered["neighbors"][1]
        old=next(x for x in all_rows if x["profile"]["player_id"]==2 and x["profile"]["tournament"]=="world-cup")
        self.assertEqual(second["distance"],old["distance"])
        self.assertEqual(second["closeness_percentile"],old["closeness_percentile"])
        wc=self.engine.neighbors(self.q.key,20,CandidateFilters(tournaments=("world-cup",)))
        self.assertEqual([x["profile"]["player_id"] for x in wc["neighbors"]],[2,4])

    def test_explanation_and_zero(self):
        r=self.engine.neighbors(self.q.key,1)["neighbors"][0]
        self.assertAlmostEqual(sum(x["squared_contribution"] for x in r["explanation"]["features"]),r["squared_distance"])
        self.assertAlmostEqual(sum(x["difference_share_pct"] for x in r["explanation"]["groups"]),100)
        self.assertEqual(r["explanation"]["largest_gap_features"],["passes"])
        e=SimilarityEngine({"DM":RoleSpec("DM",self.specs["DM"].features,2)},
                           [self.q,profile(9,"world-cup",(0,0,0))])
        row=e.neighbors(self.q.key,1)["neighbors"][0]
        self.assertEqual(row["distance"],0)
        self.assertEqual(row["closeness_percentile"],50)
        self.assertEqual(row["explanation"]["largest_gap_features"],[])
        self.assertTrue(all(x["difference_share_pct"] is None for x in row["explanation"]["features"]))

    def test_score_midrank(self):
        reference=[0.,1.,1.,3.]
        self.assertEqual(closeness_percentile(1,reference),50)
        self.assertEqual(closeness_percentile(2,reference),25)
        self.assertEqual(closeness_percentile(4,reference),0)
        with self.assertRaises(ValueError):
            closeness_percentile(1,[])

    def test_context_does_not_change_ranking(self):
        first=self.engine.neighbors(self.q.key,5)["neighbors"]
        second=SimilarityEngine(self.specs,self.profiles,{p.key:{"goals":100-p.key.player_id} for p in self.profiles}).neighbors(self.q.key,5)["neighbors"]
        self.assertEqual([(x["profile"],x["distance"],x["closeness_percentile"]) for x in first],
                         [(x["profile"],x["distance"],x["closeness_percentile"]) for x in second])

    def test_lookup_and_validation(self):
        self.assertEqual(self.engine.find("alvaro")[0].key,self.q.key)
        with self.assertRaisesRegex(ValueError,"Ambiguous"):
            self.engine.resolve(1)
        self.assertEqual(self.engine.resolve(1,"DM","euro-2024"),self.q.key)
        with self.assertRaises(ValueError):
            self.engine.resolve(999)
        for k in (0,-1,True,1.5):
            with self.assertRaises(ValueError):
                self.engine.neighbors(self.q.key,k)
        for kw in ({"min_minutes":float("nan")},{"tournaments":("invalid",)},{"team_ids":(-1,)}):
            with self.assertRaises(ValueError):
                CandidateFilters(**kw)

    def test_empty_and_export(self):
        empty=self.engine.neighbors(self.q.key,5,CandidateFilters(team_ids=(42,)))
        self.assertEqual(empty["returned"],0)
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"empty.csv"
            export_csv(empty,output)
            self.assertIn("closeness_percentile",output.read_text())
            export_csv(self.engine.neighbors(self.q.key,2),output)
            with output.open() as f:
                self.assertEqual(len(list(csv.DictReader(f))),2)
