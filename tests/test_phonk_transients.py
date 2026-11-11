import json
import shutil
import subprocess
import unittest

import numpy as np

from config import ROOT
from reactive_spectrum import BeatSpectrum, SAMPLE_RATE


class PhonkTransientTests(unittest.TestCase):
    def test_six_kicks_pop_above_sustained_music_and_release_between_beats(self):
        for fps in (24,30):
            detector=BeatSpectrum(fps=fps)
            t=np.arange(SAMPLE_RATE*3)/SAMPLE_RATE
            samples=.65*np.sin(2*np.pi*80*t)*np.exp(-(t % .5)/.045)+.03*np.sin(2*np.pi*650*t)
            peaks=[]
            for frame in range(fps*3):
                hop=samples[round(frame*SAMPLE_RATE/fps):round((frame+1)*SAMPLE_RATE/fps)]
                peaks.append(float(detector.update(hop).max()))
            for beat in range(6):
                start=round(beat*fps*.5)
                peak=max(peaks[start:start+3])
                rest=max(peaks[start+round(fps*.34):start+round(fps*.46)])
                self.assertGreater(peak,.65,(fps,beat,peak))
                self.assertLess(rest,peak*.35,(fps,beat,rest))

    @unittest.skipUnless(shutil.which('node'),'Node required for browser parity')
    def test_preview_and_export_use_same_transient_response(self):
        spectrum=BeatSpectrum()
        packets=[]
        expected=[]
        for index in range(45):
            t=(np.arange(1470)+index*1470)/SAMPLE_RATE
            samples=.55*np.sin(2*np.pi*80*t)*np.exp(-(t % .5)/.045)
            expected.append(spectrum.update(samples).tolist())
            magnitudes=np.abs(np.fft.rfft(spectrum.history*spectrum.window))*spectrum.window_scale
            packets.append({'magnitudes':magnitudes.tolist(),'rms':float(np.sqrt(np.mean(samples*samples)))})
        script="""
const fs=require('fs'), Spectrum=require('./web/spectrum.js');
const spectrum=new Spectrum();
const packets=JSON.parse(fs.readFileSync(0,'utf8'));
console.log(JSON.stringify(packets.map(p=>Array.from(spectrum.update(p.magnitudes,p.rms)))));
"""
        result=subprocess.run(['node','-e',script],input=json.dumps(packets),cwd=ROOT,
                              text=True,capture_output=True,check=True)
        # The cumulative Python band sums lose a few low-energy digits when
        # subtracting nearby totals; this tolerance is below .002 display pixel.
        np.testing.assert_allclose(json.loads(result.stdout),expected,rtol=1e-5,atol=1e-5)


if __name__=='__main__':
    unittest.main()
