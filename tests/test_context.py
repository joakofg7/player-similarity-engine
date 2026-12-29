import hashlib
import json
import shutil
import subprocess
import unittest
from collections import Counter
from pathlib import Path
try:
    import numpy as np
except ImportError:
    np=None # Preserve the existing standard-library CI contract.
from pse.league_context import match_context, fit_context, predict, evaluate_one, top_indices, LEAGUE_FIELDS

ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

class ContextTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit=json.loads((ROOT/'snapshot/phase10/context_audit.json').read_text())
        cls.manifest=json.loads((ROOT/'docs/context-data/manifest.json').read_text())
        cls.rows=[]
        for asset in cls.manifest['assets']:
            s=(ROOT/asset['path']).read_text()
            cls.rows.extend(json.loads(s.split('.concat(',1)[1].rsplit(');',1)[0]))

    def test_leave_player_out(self):
        target=Counter(open_passes=20,pass_geometry=20,long_passes=4,location_events=30,x_sum=1500)
        peers=Counter(open_passes=100,pass_geometry=100,long_passes=20,location_events=200,x_sum=11000)
        opponent=Counter(open_passes=180,pass_geometry=180,long_passes=45,location_events=250,x_sum=12500)
        key=('england',1,5,'FWD')
        fixtures={1:{'league':'england','teams':{'1':{'side':'home'},'2':{'side':'away'}}}}
        totals={('england',1,1):[540,peers+target],('england',1,2):[900,opponent]}
        a=match_context(key,(1,90,target),totals,fixtures)
        for observed,expected in zip(a,[20,18,.2,.25,.55,.5,1]):
            self.assertAlmostEqual(observed,expected)
        extra=Counter(open_passes=100,pass_geometry=100,long_passes=50,location_events=100,x_sum=1000)
        totals['england',1,1][1].update(extra)
        self.assertEqual(a,match_context(key,(1,90,target+extra),totals,fixtures))
        del totals['england',1,2]
        self.assertIsNone(match_context(key,(1,90,target),totals,fixtures))

    @unittest.skipUnless(np is not None,"Install requirements-phase4.txt for numeric context fit")
    def test_frozen_context_fit(self):
        X=np.array([[0,1],[1,1],[2,1],[3,1]],float)
        Y=np.column_stack([X[:,0]*3, X[:,0]*-2+1])
        model=fit_context(X,Y)
        old=json.dumps(model)
        pred=predict(np.array([[100,1],[-100,1]]),model)
        self.assertTrue(np.isfinite(pred).all())
        self.assertEqual(old,json.dumps(model))
        np.testing.assert_allclose(pred[0],predict(np.array([[1000,1]]),model)[0])
        self.assertEqual(model['scale'][1],1)

    def test_public_integrity(self):
        self.assertEqual(sha(ROOT/'docs/context.html'),self.manifest['html_sha256'])
        self.assertEqual(self.audit['publication'],self.manifest)
        for a in self.manifest['assets']:
            self.assertEqual(sha(ROOT/a['path']),a['sha256'])
        self.assertEqual(len(self.rows),1412)
        self.assertEqual(len({tuple(r[:4]) for r in self.rows}),1412)
        self.assertEqual(sum(r[8] is not None for r in self.rows),1119)
        self.assertEqual(self.audit['video_reviews_completed'],0)
        self.assertEqual(self.audit['independent_scout_labels'],0)
        self.assertIn('context.html', (ROOT/'docs/index.html').read_text())
        self.assertIn('context.html', (ROOT/'docs/cases.html').read_text())
        if shutil.which('node'):
            subprocess.run(['node','tests/test_context.js'],cwd=ROOT,check=True,capture_output=True,text=True)

    @unittest.skipUnless(np is not None,"Install requirements-phase4.txt for numeric context parity")
    def test_frozen_residuals_and_recompute_temporal_metrics(self):
        for role,info in self.audit['roles'].items():
            rows=[r for r in self.rows if r[3]==role]
            held=[r for r in rows if r[8] is not None]
            keys=[tuple(r[:4]) for r in rows]
            common=[tuple(r[:4]) for r in held]
            w=np.array([f['weight'] for f in info['features']])
            for group,col in [(rows,7),(held,8)]:
                X=np.array([r[col][2]+[float(r[0]==l) for l in LEAGUE_FIELDS] for r in group])
                Y=np.array([r[col][3] for r in group])
                A=np.array([r[col][4] for r in group])
                np.testing.assert_allclose(Y-predict(X,info['context_model']),A,rtol=0,atol=2e-8)
            for mode,j in [('baseline',3),('adjusted',4)]:
                O=np.array([r[7][j] for r in rows]);H=np.array([r[8][j] for r in held])
                self.assertEqual(evaluate_one(O,H,keys,common,w),info[mode])
                case=next(c for c in self.audit['cases'] if c['role']==role)
                idx=next(i for i,r in enumerate(rows) if r[2]==case['reference_id'])
                ranks=top_indices(O[idx],case['reference_id'],O,keys,w)
                self.assertEqual([rows[i][2] for i in ranks],[v['id'] for v in case[mode]])
                np.testing.assert_allclose([np.sqrt(np.sum((O[idx]-O[i])**2*w)) for i in ranks],[v['distance'] for v in case[mode]],atol=1e-8,rtol=0)

if __name__=='__main__':unittest.main()
