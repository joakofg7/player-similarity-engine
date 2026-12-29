import hashlib
import json
from pathlib import Path
import math
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pse.league_casebook import partition, summarize, evaluate, CUTOFF, np
from pse.league_casebook_publish import cue_classes, clock, CUE_TYPES
from pse.league import apply_scaler

ROOT=Path(__file__).resolve().parents[1]
def event(typ,sub,tags=(),positions=(),period="1H",seconds=600):
    return {"eventId":typ,"subEventId":sub,"positions":list(positions),"tags":[{"id":x} for x in tags],"matchPeriod":period,"eventSec":seconds}

class TemporalRules(unittest.TestCase):
    def test_strict_chronological_cutoff(self):
        parts=[(3,60,{}),(1,60,{}),(2,90,{})]
        fixtures={1:{"date":"2017-12-31 23:59:59"},2:{"date":CUTOFF},3:{"date":"2018-02-01 11:00:00"}}
        a,b=partition(parts,fixtures)
        self.assertEqual([x[0] for x in a],[1])
        self.assertEqual({x[0] for x in b},{2,3})
        with self.assertRaisesRegex(ValueError,"duplicate"):partition(parts+[parts[0]],fixtures)
    def test_exposure_both_gates(self):
        self.assertIsNone(summarize([(i,90,{}) for i in range(4)]))
        self.assertIsNone(summarize([(i,60,{}) for i in range(5)]))
        r=summarize([(i,90,{"open_passes":10}) for i in range(5)])
        self.assertEqual((r["minutes"],r["matches"],r["values"]["open_passes_per90"]),(450,5,10))
    def test_cue_classification_matches_source_semantics(self):
        pass_event=event(8,85,[301],[{"x":50,"y":50},{"x":72,"y":50}])
        self.assertEqual(cue_classes(pass_event,"DEF"),["progression"])
        self.assertEqual(cue_classes(pass_event,"MID"),["final_third","creation"])
        self.assertEqual(cue_classes(pass_event,"FWD"),["creation"])
        self.assertEqual(cue_classes(event(3,35,[101]),"FWD"),[]) # penalty not an open-play shot
        self.assertEqual(cue_classes(event(10,100,[101]),"FWD"),["shot"])
        self.assertEqual(cue_classes(event(1,11,[503]),"FWD"),["take_on"])
        self.assertEqual(clock(event(8,85,period="2H",seconds=601)),3301)
        self.assertIsNone(clock(event(8,85,seconds=2701)))
        self.assertIsNone(clock(event(8,85,period="E1")))
    @unittest.skipUnless(np is not None,"Install numeric dependencies")
    def test_shortlist_and_control_independent_of_holdout(self):
        # Deliberately change the test values dramatically. Frozen train selections remain identical.
        train={};test={};meta={};anchors=[]
        for n,role in enumerate(("DEF","MID","FWD")):
            anchors.append(("england",100*n+1,role,role))
            for j in range(1,15):
                i=100*n+j;k=("england",j,i,role)
                row={"values":{"x":float(j)},"minutes":600,"matches":8,"parts":[]}
                train[k]=row;test[k]={**row,"values":{"x":float(15-j)}}
                meta[k]={"league":k[0],"teamId":k[1],"id":k[2],"role":k[3],"team":str(j),"name":str(i),"fullName":str(i)}
        spec=[{"name":"x","weight":1.0}]
        def fit(role,rows):
            self.assertEqual(len(rows),14)
            self.assertEqual([r["values"]["x"] for r in rows],[float(x) for x in range(1,15)])
            return spec
        def v(vals,spec):return np.array([vals["x"]])
        with patch("pse.league_casebook.fit_role",side_effect=fit),patch("pse.league_casebook.vector",side_effect=v):
            a,c1=evaluate(train,test,meta,{},anchors)
            changed={k:{**r,"values":{"x":r["values"]["x"]**2 + 77*k[1]}} for k,r in test.items()}
            b,c2=evaluate(train,changed,meta,{},anchors)
        signature=lambda cs:[(x["reference"]["id"],[(r["id"],r["rank"],r["distance"]) for r in x["candidates"]],x["control"]["id"],x["control"]["rank"]) for x in cs]
        self.assertEqual(signature(c1),signature(c2))
        self.assertTrue(all(x["control"]["rank"]==7 for x in c1))

class PublicCasebook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a=json.loads((ROOT/"snapshot/phase8/casebook_audit.json").read_text())
        cls.html=(ROOT/"docs/cases.html").read_text()
        cls.payload=json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',cls.html,re.S)[1])
    def test_snapshot_and_cutoff(self):
        a=self.a;self.assertEqual(a["status"],"PASS")
        self.assertEqual(a["cutoff_utc"],CUTOFF)
        self.assertEqual((a["matches_before"],a["matches_after"]),(909,917))
        self.assertEqual(sum(r["train_profiles"] for r in a["roles"].values()),1415)
        self.assertEqual(sum(r["common_profiles"] for r in a["roles"].values()),1124)
        self.assertEqual(hashlib.sha256(self.html.encode()).hexdigest(),a["casebook_html_sha256"])
        self.assertEqual(self.payload["cases"],a["cases"])
        for role,r in a["roles"].items():
            self.assertGreater(r["mean_common_top5_overlap_pct"],r["random_expected_overlap_pct"])
            self.assertAlmostEqual(r["random_expected_overlap_pct"],500/(r["common_identities"]-1),places=2)
            self.assertLessEqual(r["original_top5_recovered_pct"],r["original_top5_identity_available_pct"])
    def test_case_distances_and_no_identity_duplicates(self):
        for c in self.a["cases"]:
            ref=c["reference"];r=self.a["roles"][ref["role"]]
            self.assertEqual(c["review_status"],"pending")
            candidates=c["candidates"];control=c["control"];rows=candidates+[control]
            self.assertEqual([q["rank"] for q in candidates],list(range(1,6)))
            self.assertEqual(control["rank"],(c["candidate_pool_identities"]+1)//2)
            self.assertGreater(control["rank"],5)
            self.assertEqual(len({q["id"] for q in rows}),6)
            self.assertNotIn(ref["id"],{q["id"] for q in rows})
            spec=r["features"];z=lambda p:[apply_scaler(v,s) for v,s in zip(p["raw"],spec)]
            squared=lambda a,b:sum(s["weight"]*(u-v)**2 for s,u,v in zip(spec,z(a),z(b)))
            for q in rows:
                self.assertAlmostEqual(math.sqrt(squared(ref["train"],q["train"])),q["distance"],places=5)
                if q["same_club_holdout"]:
                    self.assertAlmostEqual(math.sqrt(squared(ref["test"],q["test"])),q["holdout_distance_same_club"],places=5)
                else:self.assertIsNone(q["test"])
            self.assertEqual(c["original_top5_recovered"],sum(q["holdout_identity_rank"] is not None and q["holdout_identity_rank"]<=5 for q in candidates))
    def test_video_cues_and_status(self):
        a=self.a;f=[(p["role"],m) for c in a["cases"] for p in [c["reference"],*c["candidates"],c["control"]] for m in p["review_fixtures"]]
        self.assertEqual(len(f),42);self.assertEqual(sum(len(x["cues"]) for _,x in f),108)
        self.assertEqual(a["review_evidence"]["video_reviews_completed"],0)
        for role,m in f:
            self.assertGreaterEqual(m["date"],"2018-01-01")
            self.assertGreaterEqual(m["minutes"],60)
            self.assertEqual(len({x["kind"] for x in m["cues"]}),len(m["cues"]))
            for cue in m["cues"]:
                self.assertTrue(0<=cue["second"]<=5400 and cue["kind"] in CUE_TYPES[role])
        for url in [x["url"] for links in self.payload["fixture_links"].values() for x in links]:
            self.assertTrue(url.startswith("https://"))
    @unittest.skipUnless(shutil.which("node"),"Node required for JS syntax check")
    def test_bilingual_script_syntax(self):
        script=re.search(r'<script>\s*([\s\S]+?)</script>',self.html)[1]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"cases.js";p.write_text(script)
            subprocess.run(["node","--check",str(p)],check=True,capture_output=True,text=True)
        self.assertIn('mode="blind"',script);self.assertIn("rankSeen:s.rankWasVisible",script)
        self.assertIn("URL.createObjectURL",script)
        self.assertIn('video_reviews_completed":0',self.html)
        self.assertIn('casebookLink', (ROOT/"docs/index.html").read_text())
