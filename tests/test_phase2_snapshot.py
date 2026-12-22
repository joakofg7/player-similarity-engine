"""Opt-in real Phase 1 store acceptance; no player data in CI."""
import csv
import json
import os
from pathlib import Path
import tempfile
import unittest
from pse.prepare import prepare, load_phase1, OUTPUTS
from pse.source import digest


@unittest.skipUnless(os.environ.get("PSE_PHASE1"), "set verified phase-1 directory")
class Phase2Snapshot(unittest.TestCase):
    def test_rebuild_is_deterministic_and_matches_phase1(self):
        path=Path(os.environ["PSE_PHASE1"])
        with tempfile.TemporaryDirectory() as root:
            a,b=Path(root)/"a",Path(root)/"b"
            q=prepare(path,a)
            r=prepare(path,b)
            self.assertEqual(q,r)
            self.assertEqual(q["profiles"],305)
            self.assertEqual(q["unique_player_ids"],272)
            self.assertEqual(q["passed_checks"],q["total_checks"])
            self.assertEqual(sum(len(s["features"]) for s in q["role_specs"].values()),42)
            self.assertEqual(q["performance_missing"]["dribble_completion_pct"],217)
            for name in (*OUTPUTS,"quality_report.json"):
                self.assertEqual(digest(a/name),digest(b/name))
            vectors=json.loads((a/"style_vectors.json").read_text())
            self.assertEqual(vectors["spec_sha256"],digest(a/"style_spec.json"))
            self.assertEqual(len(vectors["profiles"]),305)
            with (a/"performance_context.csv").open(newline="",encoding="utf-8") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(sum(r["dribble_completion_pct"]=="" for r in rows),217)
            self.assertEqual(len(rows),305)

    def test_tampered_phase1_artifact_fails_before_fit(self):
        source=Path(os.environ["PSE_PHASE1"])
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            for name in ("quality_report.json","player_tournament_role.csv"):
                (root/name).write_bytes((source/name).read_bytes())
            with (root/"player_tournament_role.csv").open("a") as f:
                f.write("\n")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                load_phase1(root)


if __name__=="__main__":
    unittest.main()
