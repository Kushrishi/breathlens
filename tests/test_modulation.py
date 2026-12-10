# SPDX-License-Identifier: GPL-3.0-or-later
import csv
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from breathlens_modulation.cli import generate, main, read_channels, study
from breathlens_modulation.count_advanced import count_advanced, estimates


class ModulationTests(unittest.TestCase):
    def test_original_rrest_adaptation(self):
        import breathlens_modulation.count_advanced as module
        self.assertEqual(sha256(Path(module.__file__).read_bytes()).hexdigest(),'52b33cf94f6d46fba3c223940dac4c2cf2aa54de867813b5fbc8ce34107e7d46')
        triangle=np.tile([0.,1.,2.,3.,4.,3.,2.,1.],30)
        self.assertEqual(count_advanced(triangle),30)
        self.assertTrue(np.isnan(count_advanced(np.ones(240))))
        self.assertEqual(estimates([triangle]*3),[30]*5)

    def test_fusion_and_missingness(self):
        t,x,ref=generate(8)
        r=study(t,x,ref,'Generated',{'type':'generated'})
        self.assertEqual(r['intervals'][3]['rates'],[20.,40.,20.,20.,None])
        self.assertEqual(r['intervals'][4]['rates'][3:],[None,None])
        self.assertEqual(r['intervals'][6]['rates'],[None]*5)
        self.assertEqual(r['intervals'][3]['ref'],20)
        self.assertEqual([c['end'] for c in r['intervals']],list(range(60,481,60)))

    def test_clock_and_absent_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'channels.csv'
            def write(times):
                with p.open('w',newline='') as f:
                    w=csv.writer(f);w.writerow(['seconds','floor','amplitude','interval'])
                    for t in times:w.writerow([t,1,'',1])
            write(17.5+np.arange(240)/4)
            t,x,ref=read_channels(p)
            self.assertEqual(t[0],17.5);self.assertEqual(ref,[None])
            self.assertTrue(np.isnan(x[1]).all())
            write(np.r_[np.arange(239)/4,90.])
            with self.assertRaisesRegex(ValueError,'4 Hz clock'):read_channels(p)
            write(np.arange(239)/4)
            with self.assertRaisesRegex(ValueError,'complete'):read_channels(p)

    def test_portable_exact_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            for folder in ['one','two']:main(['demo','--out',str(base/folder)])
            for name in ['recording.json','index.html']:
                self.assertEqual((base/'one'/name).read_bytes(),(base/'two'/name).read_bytes())
            envelope=json.loads((base/'one/recording.json').read_bytes())
            self.assertEqual(sha256(envelope['body'].encode()).hexdigest(),envelope['sha256'])
            with self.assertRaises(SystemExit):main(['demo','--out',str(base/'one')])

if __name__=='__main__':unittest.main()
