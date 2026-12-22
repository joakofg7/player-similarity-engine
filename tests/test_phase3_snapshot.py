"""Opt-in acceptance tests using the private, locally built Phase 2 outputs."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from pse.retrieval_audit import audit
from pse.similarity import SimilarityEngine
from pse.source import digest


@unittest.skipUnless(os.environ.get("PSE_PHASE2"),"Set PSE_PHASE2 to a local Phase 2 build")
class RealRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.phase2=Path(os.environ["PSE_PHASE2"])
        cls.engine=SimilarityEngine.load(cls.phase2)

    def test_complete_retrieval_audit(self):
        report=audit(self.engine)
        self.assertEqual(report["status"],"PASS")
        self.assertEqual(report["queries_evaluated"],305)
        self.assertEqual(report["unique_player_ids"],272)
        self.assertEqual(report["passed_checks"],19)
        self.assertEqual(report,audit(SimilarityEngine.load(self.phase2)))

    def test_real_repeat_identity(self):
        matches=self.engine.find(player_id=6765)
        self.assertEqual(len(matches),2)
        q=self.engine.resolve(6765,"DM","euro-2024")
        self.assertEqual(self.engine.neighbors(q,5)["returned"],5)
        self.assertTrue(all(r["profile"]["player_id"]!=6765 for r in self.engine.neighbors(q,100)["neighbors"]))

    def test_tampered_artifacts_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)
            shutil.copytree(self.phase2,target,dirs_exist_ok=True)
            vectors=target/"style_vectors.json"
            v=json.loads(vectors.read_text())
            v["profiles"][0]["normalized"][0]+=1
            vectors.write_text(json.dumps(v))
            with self.assertRaisesRegex(ValueError,"hash/size mismatch"):
                SimilarityEngine.load(target)
            report=target/"quality_report.json"
            r=json.loads(report.read_text())
            r["artifacts"]["style_vectors.json"].update(sha256=digest(vectors),bytes=vectors.stat().st_size)
            report.write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError,"Normalized vector"):
                SimilarityEngine.load(target)
