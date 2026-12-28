"""Public demo isolation and opt-in historical JavaScript/Python parity."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from pse.similarity import SimilarityEngine, ProfileKey

ROOT=Path(__file__).resolve().parents[1]
def payload(path):
    return json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>',path.read_text(),re.S)[1])

class PublicDashboardTests(unittest.TestCase):
    def test_isolated_demo(self):
        p=payload(ROOT/"docs/index.html")
        self.assertEqual(p["mode"],"demo")
        self.assertIsNone(p["revision"])
        self.assertEqual(len(p["profiles"]),108)
        self.assertEqual(len(p["roles"]),6)
        self.assertEqual({x["t"] for x in p["profiles"]},{"demo-a","demo-b"})
        self.assertTrue(all(x["name"].startswith(x["role"]+" · ") for x in p["profiles"]))
        self.assertTrue(all(0 <= x["valid"] <= x["attempts"] for x in p["profiles"]))
    @unittest.skipUnless(shutil.which("node"),"Node.js required")
    def test_public_interactions(self):
        subprocess.run(["node",str(ROOT/"tests/test_dashboard.js"),str(ROOT/"docs/index.html")],check=True,capture_output=True,text=True)

@unittest.skipUnless(os.environ.get("PSE_PHASE2") and os.environ.get("PSE_PRIVATE_DASHBOARD") and shutil.which("node"),"Set PSE_PHASE2, PSE_PRIVATE_DASHBOARD and install Node.js")
class HistoricalDashboardTests(unittest.TestCase):
    def test_browser_engine_exact_retrieval(self):
        private=Path(os.environ["PSE_PRIVATE_DASHBOARD"])
        engine=SimilarityEngine.load(Path(os.environ["PSE_PHASE2"]))
        self.assertEqual(payload(private)["mode"],"private")
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"ranking.json"
            subprocess.run(["node",str(ROOT/"tests/test_dashboard.js"),str(private),str(out)],check=True,capture_output=True,text=True)
            rows=json.loads(out.read_text())
        self.assertEqual(len(rows),305)
        count=0
        for row in rows:
            expected=engine.neighbors(ProfileKey(*row["key"]),20)["neighbors"]
            self.assertEqual(len(expected),len(row["neighbors"]))
            for wanted,actual in zip(expected,row["neighbors"]):
                p=wanted["profile"]
                self.assertEqual(actual["key"],[p["tournament"],p["team_id"],p["player_id"],p["role"]])
                self.assertTrue(math.isclose(actual["distance"],wanted["distance"],abs_tol=1e-10))
                self.assertTrue(math.isclose(actual["score"],wanted["closeness_percentile"],abs_tol=1e-10))
                count+=1
        self.assertEqual(count,6020)
