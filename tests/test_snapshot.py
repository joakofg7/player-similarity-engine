"""Opt-in real-cache acceptance; no network or private exports in CI."""
import csv
import os
from pathlib import Path
import tempfile
import unittest

from pse.build import build
from pse.source import digest


@unittest.skipUnless(os.environ.get("PSE_WORLD_CUP") and os.environ.get("PSE_EURO"), "set both real-cache paths")
class SnapshotTests(unittest.TestCase):
    def test_pinned_snapshot_and_deterministic_rebuild(self):
        raw={"world-cup":Path(os.environ["PSE_WORLD_CUP"]),"euro-2024":Path(os.environ["PSE_EURO"])}
        with tempfile.TemporaryDirectory() as root:
            a,b=Path(root)/"a",Path(root)/"b"
            d=build(raw,a)
            e=build(raw,b)
            self.assertEqual(d["status"],"PASS")
            self.assertEqual(d["passed_checks"],d["total_checks"])
            self.assertEqual(d["audit"]["source_events"],422561)
            self.assertEqual(d["audit"]["attributed_actions"],291056)
            self.assertEqual(d["profiles"],1932)
            self.assertEqual(d["eligible_profiles"],305)
            self.assertEqual(d["unique_player_ids"],1021)
            self.assertEqual(d["eligible_unique_player_ids"],272)
            self.assertEqual(d["unallocated_feature_events"],0)
            self.assertEqual(d["audit"]["invalid_provider_lineup_players"],76)
            self.assertEqual(d,e)
            for name in ("player_tournament_role.csv","player_match_role.csv","quality_report.json"):
                self.assertEqual(digest(a/name),digest(b/name))
            with (a/"player_tournament_role.csv").open(newline="",encoding="utf-8") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(sum(r["eligible_cohort"]=="True" for r in rows),305)
            self.assertTrue(all(float(r["minutes"])>=270 for r in rows if r["eligible_cohort"]=="True"))


if __name__=="__main__":
    unittest.main()
