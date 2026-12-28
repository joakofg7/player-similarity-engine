import bisect
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from pse.league import exposure,event_counts,values,decode_catalog_name
from pse.league_dashboard import checked_payload
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
def fixture():
    return {"lineup":[{"playerId":i,"redCards":"0"} for i in range(1,12)],
            "bench":[{"playerId":12,"redCards":"0"},{"playerId":13,"redCards":"0"}],
            "substitutions":[{"playerOut":2,"playerIn":12,"minute":60}]}
def e(typ,sub,tags=(),positions=()):
    return {"eventId":typ,"subEventId":sub,"positions":list(positions),"tags":[{"id":x} for x in tags]}

class LeagueRules(unittest.TestCase):
    def test_catalogue_name_unicode(self):
        self.assertEqual(decode_catalog_name(r"Bayern M\u00fcnchen"),"Bayern München")
        self.assertEqual(decode_catalog_name("Cádiz"),"Cádiz")
    def test_substitute_and_dismissal(self):
        f=fixture();f["lineup"][0]["redCards"]="40";ex=exposure(f)
        self.assertEqual(ex[1],(0,40));self.assertEqual(ex[2],(0,60));self.assertEqual(ex[12],(60,90))
        self.assertEqual(sum(b-a for a,b in ex.values()),940)
    def test_invalid_substitution_excluded(self):
        f=fixture();f["substitutions"]="null"
        with self.assertRaisesRegex(ValueError,"missing substitution"):exposure(f)
        f=fixture();f["substitutions"][0]["playerOut"]=13
        with self.assertRaisesRegex(ValueError,"invalid substitution"):exposure(f)
    def test_stoppage_substitution_zero_nominal_minutes(self):
        f=fixture();f["substitutions"][0]["minute"]=93
        self.assertEqual(exposure(f)[12],(90,90))
    def test_event_semantics(self):
        c=Counter();a=Counter()
        event_counts(e(8,80,[1801,302],[{"x":50,"y":50},{"x":90,"y":50}]),c,a)
        event_counts(e(10,100,[101],[{"x":88,"y":40}]),c,a)
        event_counts(e(3,35,[101],[{"x":90,"y":50}]),c,a)
        event_counts(e(1,11,[503],[{"x":50,"y":10}]),c,a)
        event_counts(e(1,12,[1401],[{"x":15,"y":10}]),c,a)
        self.assertEqual(c["open_passes"],1);self.assertEqual(c["key_passes"],1);self.assertEqual(c["box_entry_passes"],1)
        self.assertEqual(c["nonpenalty_shots"],1);self.assertEqual(c["shot_goals"],1)
        self.assertEqual(c["take_ons"],1);self.assertEqual(c["ground_def_duels"],1)
        self.assertEqual(c["interceptions"],1);self.assertEqual(c["location_events"],4)
    def test_missing_geometry_and_subevent(self):
        c=Counter();a=Counter();event_counts(e(8,"",[],[{"x":10,"y":50}]),c,a)
        self.assertEqual(c["open_passes"],1);self.assertEqual(c["pass_geometry"],0)
        self.assertEqual(a["missing_subevent_id"],1);self.assertEqual(a["pass_geometry_missing"],1)
        self.assertIsNone(values(90,c)["long_pass_share"])

class PublishedLeague(unittest.TestCase):
    def test_manifest_and_public_profile_checks(self):
        base=ROOT/"docs";manifest=json.loads((base/"league-data/manifest.json").read_text())
        self.assertEqual(manifest["index_sha256"],hashlib.sha256((base/"index.html").read_bytes()).hexdigest())
        profiles=[]
        for a in manifest["asset_files"]:
            f=ROOT/a["path"];self.assertEqual(a["sha256"],hashlib.sha256(f.read_bytes()).hexdigest())
            payload=json.loads(f.read_text().split(".concat(",1)[1][:-3])
            self.assertEqual(len(payload),a["profiles"]);profiles+=payload
        self.assertEqual(len(profiles),1499)
        self.assertEqual(len({p["id"] for p in profiles}),1492)
        self.assertEqual(len({p["t"] for p in profiles}),5)
        self.assertEqual(len({p["role"] for p in profiles}),3)
        self.assertTrue(all(p["minutes"]>=900 and p["matches"]>=10 for p in profiles))
        self.assertTrue(all("parts" not in p and "counts" not in p for p in profiles))
        self.assertTrue(all(r"\u" not in p[k] for p in profiles for k in ("name","fullName","team")))
    @unittest.skipUnless(shutil.which("node"),"Node required for browser-script acceptance")
    def test_all_queries_and_exact_python_parity(self):
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"browser.json"
            subprocess.run(["node",str(ROOT/"tests/test_dashboard.js"),str(ROOT/"docs/index.html"),str(output)],check=True,capture_output=True,text=True)
            result=json.loads(output.read_text())
        html=(ROOT/"docs/index.html").read_text()
        import re
        meta=json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>',html,re.S)[1])
        manifest=json.loads((ROOT/"docs/league-data/manifest.json").read_text())
        profiles=[]
        for a in manifest["asset_files"]:
            profiles.extend(json.loads((ROOT/a["path"]).read_text().split(".concat(",1)[1][:-3]))
        key=lambda p:(p["t"],p["teamId"],p["id"],p["role"])
        by_key={key(p):p for p in profiles}; count=0
        self.assertEqual(len(result),len(profiles))
        for role,spec in meta["roles"].items():
            cs=sorted((p for p in profiles if p["role"]==role), key=key)
            w=[f["weight"] for f in spec["features"]]
            def dist(a,b):return math.sqrt(sum(wi*(x-y)**2 for wi,x,y in zip(w,a["z"],b["z"])))
            ref=sorted(dist(a,b) for i,a in enumerate(cs) for b in cs[i+1:] if a["id"]!=b["id"])
            for row in result:
                if row["key"][-1]!=role:continue
                q=by_key[tuple(row["key"])]; seen={q["id"]};expected=[]
                for dd,c in sorted(((dist(q,c),c) for c in cs if c["id"]!=q["id"]),key=lambda x:(x[0],key(x[1]))):
                    if c["id"] in seen:continue
                    seen.add(c["id"]);expected.append((dd,c))
                    if len(expected)==20:break
                self.assertEqual(len(expected),len(row["neighbors"]))
                for (d,c),a in zip(expected,row["neighbors"]):
                    self.assertEqual(key(c),tuple(a["key"]))
                    self.assertAlmostEqual(d,a["distance"],places=10)
                    left=bisect.bisect_left(ref,d);right=bisect.bisect_right(ref,d)
                    score=100*(len(ref)-right+(right-left)/2)/len(ref)
                    # Allow less than .005 score pts for floating-point tie edges, below display precision.
                    self.assertLess(abs(score-a["score"]),.005)
                    count+=1
        self.assertEqual(count,1499*20)
