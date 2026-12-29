import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest
try:
    import numpy as np
except ImportError:
    np=None
from pse.league_transfer import (GATES,MODES,neutral_context,club_reference,load_frozen,passes_gate,calculate,residual,ROLE_NAMES)

ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit=json.loads((ROOT/'snapshot/phase11/transfer_audit.json').read_text())
        cls.manifest=json.loads((ROOT/'docs/transfer-data/manifest.json').read_text())
        cls.rows={}
        for asset in cls.manifest['assets']:
            text=(ROOT/asset['path']).read_text()
            cls.rows.setdefault(asset['tournament'],[]).extend(json.loads(text.split('.concat(',1)[1].rsplit(');',1)[0]))

    def test_public_integrity_and_lineage(self):
        self.assertEqual(self.audit['publication'],self.manifest)
        self.assertEqual(sha(ROOT/'docs/transfer.html'),self.manifest['html_sha256'])
        frozen,rows,h=load_frozen(ROOT)
        self.assertEqual(h,self.audit['frozen_phase10_sha256'])
        self.assertEqual(self.audit['training_profiles'],1412)
        self.assertEqual(len(club_reference(rows)),1119)
        self.assertEqual(self.audit['video_reviews_completed'],0)
        self.assertTrue(self.audit['no_refit'])
        for a in self.manifest['assets']:self.assertEqual(sha(ROOT/a['path']),a['sha256'])
        for t,rows in self.rows.items():
            n=len(rows)
            self.assertEqual(n,len({p['id'] for p in rows}))
            self.assertEqual(n,140 if t=='world2018' else 94)
            self.assertEqual(sum(passes_gate(p['international'],'primary') for p in rows),109 if t=='world2018' else 80)
            for gate in GATES:
                for role in ROLE_NAMES:
                    self.assertEqual(sum(p['role']==role and passes_gate(p['international'],gate) for p in rows),self.audit['tournaments'][t]['results'][gate][role]['n'])
        self.assertIn('transfer.html',(ROOT/'docs/index.html').read_text())
        self.assertIn('transfer.html',(ROOT/'docs/context.html').read_text())
        if shutil.which('node'):subprocess.run(['node','tests/test_transfer.js'],cwd=ROOT,check=True,capture_output=True,text=True)

    def test_event_accounting(self):
        categories=('excluded_extra_time_or_shootout','excluded_stoppage_events','excluded_team_match_events','unassigned_events','outside_outfield_positive_exposure_events','outside_nominal_interval_events','included_outfield_events')
        for t,e,m in [('world2018',101759,64),('euro2016',78140,51)]:
            x=self.audit['tournaments'][t]['accounting']
            self.assertEqual(x['source_events'],e);self.assertEqual(x['matches'],m)
            self.assertEqual(sum(x.get(k,0) for k in categories),e)
            self.assertEqual(x['outfield_appearances'],x.get('excluded_context_appearances',0)+x['included_context_appearances'])
            self.assertEqual(x['context_excluded_fixtures'],0)

    def test_neutralization_and_deterministic_reference(self):
        center=list(range(12))
        self.assertEqual(neutral_context([1,2,3,4,5,6,99],{'center':center}),[1,2,3,4,5,6,6,7,8,9,10,11])
        p=['england',1,5,'FWD','Name','Name','Team',[800],[900]]
        other=['spain',2,5,'FWD','Name','Name','Other',[900],[901]]
        self.assertEqual(club_reference([p,other])[5],other)
        self.assertEqual(club_reference([other,p])[5],other)
        self.assertTrue(passes_gate({'minutes':270,'matches':3},'primary'))
        self.assertFalse(passes_gate({'minutes':269,'matches':5},'primary'))

    @unittest.skipUnless(np is not None,'Install requirements-phase4.txt for numeric parity')
    def test_frozen_residuals_and_recompute_every_metric(self):
        frozen,source,_=load_frozen(ROOT);club=club_reference(source)
        for t,rows in self.rows.items():
            for p in rows:
                m=frozen['roles'][p['role']]['context_model'];r=club[p['id']]
                self.assertEqual(p['club']['baseline'],r[8][3])
                self.assertEqual(p['club']['teamId'],r[1])
                for s in ('club','international'):
                    x=p[s];np.testing.assert_allclose(residual(x['baseline'],x['context'],m),x['contextAdjusted'],atol=2e-8,rtol=0)
            for gate in GATES:
                for role in ROLE_NAMES:
                    group=[p for p in rows if p['role']==role and passes_gate(p['international'],gate)]
                    w=np.array([f['weight'] for f in frozen['roles'][role]['features']])
                    att=self.audit['tournaments'][t]['results'][gate][role]
                    for mode in MODES:
                        met,detail=calculate(group,w,mode)
                        self.assertEqual(met,att[mode])
                        if gate=='primary':self.assertEqual(detail,att[mode+'_details'])
        self.assertIsNone(self.audit['tournaments']['euro2016']['results']['strict']['FWD']['baseline'])
if __name__=='__main__':unittest.main()
