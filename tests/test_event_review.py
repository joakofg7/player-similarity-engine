import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter

from pse.league_event_review import event_row, metrics, OBSERVED, FIELDS

ROOT=Path(__file__).resolve().parents[1]

def ev(typ=8,sub=85,period="1H",sec=610.25,tags=(1801,),positions=({"x":20,"y":50},{"x":40,"y":50})):
    return {"id":1,"eventId":typ,"subEventId":sub,"eventSec":sec,"matchPeriod":period,"tags":[{"id":x} for x in tags],"positions":list(positions)}

class EventTransformation(unittest.TestCase):
    def test_allowed_categories_clock_and_geometry(self):
        r=event_row(ev());self.assertEqual(r,[1,1,610.25,8,85,20,50,40,50,[1801]])
        self.assertIsNone(event_row(ev(sec=2701)))
        self.assertIsNone(event_row(ev(typ=3,sub=35)))
        self.assertIsNone(event_row(ev(period="E1")))
        r=event_row(ev(typ=10,sub=100,period="2H"));self.assertEqual(r[1],2);self.assertEqual(r[7:9],[None,None])
        self.assertEqual(event_row(ev(positions=({"x":105,"y":25},{"x":40,"y":50})))[5:9],[None,None,None,None])
    def test_accuracy_explicit_unknown_and_progressive_denominators(self):
        rows=[event_row(ev(tags=(1801,))),event_row(ev(tags=(1802,),positions=({"x":40,"y":50},{"x":20,"y":50}))),event_row(ev(tags=(1801,1802))),event_row(ev(tags=(),positions=()))]
        a=metrics(rows,90);self.assertEqual((a["passes"],a["pass_geometry"],a["passes_tagged_unambiguously"],a["passes_accurate"]),(4,3,2,1))
        self.assertEqual(a["progressive_passes"],2);self.assertEqual(a["pass_origins"],3)
        self.assertEqual(a["passes_from_own_half"],3)

class PublicReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html=(ROOT/"docs/event-review.html").read_text()
        cls.data=json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',cls.html,re.S)[1])
        cls.audit=json.loads((ROOT/"snapshot/phase9/event_review_audit.json").read_text())
        cls.phase8=json.loads((ROOT/"snapshot/phase8/casebook_audit.json").read_text())
    def test_public_status_hash_and_no_ranks(self):
        d,a=self.data,self.audit
        self.assertEqual(a["status"],"PASS")
        self.assertEqual(d["status"],"event_evidence_only")
        self.assertEqual(d["fields"],FIELDS)
        self.assertEqual((a["video_reviews_completed"],d["video_reviews_completed"],a["independent_scout_labels"],d["independent_scout_labels"]),(0,0,0,0))
        self.assertEqual(hashlib.sha256(self.html.encode()).hexdigest(),a["event_review_html_sha256"])
        self.assertEqual(a["source_manifest"],self.phase8["source_manifest"])
        for p in d["profiles"]:
            self.assertTrue({"rank","holdout_identity_rank","distance","control"}.isdisjoint(p))
    def test_fixed_phase8_matches_unchanged(self):
        c=next(x for x in self.phase8["cases"] if x["brief"]=="link_forward")
        expected={(p["id"],p["teamId"],m["matchId"],m["side"],m["minutes"]) for p in [c["reference"],*c["candidates"],c["control"]] for m in p["review_fixtures"]}
        actual={(p["id"],p["teamId"],m["matchId"],m["side"],m["minutes"]) for p in self.data["profiles"] for m in p["matches"]}
        self.assertEqual(actual,expected);self.assertEqual(len(actual),14)
        self.assertEqual(len({x[2] for x in actual}),13)
    def test_accounting_recomputed_metrics_and_unique_ids(self):
        ids=set();counts=Counter()
        for p in self.data["profiles"]:
            for m in p["matches"]:
                self.assertEqual(m["metrics"],metrics(m["events"],m["minutes"]))
                a=m["accounting"];self.assertEqual(a["source"],sum(a[k] for k in ("out_of_regulation","outside_nominal_interval","other_event_types","included")))
                self.assertEqual(a["included"],len(m["events"]));counts.update(a)
                self.assertEqual(m["events"],sorted(m["events"],key=lambda r:(r[1],r[2],r[0])))
                for r in m["events"]:
                    self.assertNotIn(r[0],ids);ids.add(r[0])
                    self.assertIn(r[1],(1,2));self.assertTrue(0<=r[2]<=2700);self.assertIn(r[3],OBSERVED)
                    self.assertTrue(m["start"]-1<=(r[1]-1)*45+r[2]/60<=m["end"]+1)
                    self.assertTrue(all(v is None or 0<=v<=100 for v in r[5:9]))
                    self.assertEqual(r[5] is None,r[6] is None);self.assertEqual(r[7] is None,r[8] is None)
                    if r[3]!=8:self.assertIsNone(r[7])
        self.assertEqual(len(ids),777);self.assertEqual(counts["source"],854);self.assertEqual(counts["out_of_regulation"],35);self.assertEqual(counts["other_event_types"],42)
        self.assertEqual(self.audit["included_events"],len(ids))
    def test_pilot_report_counts(self):
        def total(pid):
            p=next(x for x in self.data["profiles"] if x["id"]==pid);c=Counter()
            for m in p["matches"]:c.update(m["metrics"])
            return [c[k] for k in ("minutes","events","passes","nonpenalty_shots","aerial_duels","passes_from_own_half","pass_origins")]
        self.assertEqual(total(15808),[180,132,69,4,16,14,69])
        self.assertEqual(total(70129),[171,107,55,6,4,4,55])
        self.assertEqual(total(24269),[180,70,22,7,8,10,22])
    @unittest.skipUnless(shutil.which("node"),"Node required for JS check")
    def test_javascript_and_navigation(self):
        script=re.search(r'<script>\s*([\s\S]+?)</script>',self.html)[1]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"review.js";p.write_text(script);subprocess.run(["node","--check",str(p)],check=True,capture_output=True,text=True)
        self.assertIn("video_review_completed:false",script)
        self.assertIn("all_eligible_metrics",script);self.assertIn("visible_events",script)
        self.assertIn('event-review.html?lang=',(ROOT/"docs/cases.html").read_text())
        self.assertIn('cases.html?case=link_forward&lang=',self.html)
        self.assertIn('kind":"subscription"',self.html)
