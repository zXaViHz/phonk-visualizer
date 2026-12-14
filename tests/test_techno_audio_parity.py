"""Compare the browser PCM path to the exporter's FFT and spectrum."""
import json
import shutil
import subprocess
import unittest
import os
import tempfile
import wave
from pathlib import Path
from io import BytesIO

import numpy as np

from config import ROOT, find_font
from reactive_spectrum import BeatSpectrum, SAMPLE_RATE
from techno_visualizer import stream_techno_overlay
from veed_styles_core import (
    derive_veed_palette,
    frame_phase,
    overlay_geometry_for_style,
    smooth_factor,
    soft_knee_compress,
)


@unittest.skipUnless(shutil.which('node'), 'Node required')
class TechnoAudioParityTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('FFMPEG_BINARY'), 'FFmpeg required')
    def test_live_beat_pulses_match_exported_frame_markers(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'beat.wav'
            t=np.arange(SAMPLE_RATE*2)/SAMPLE_RATE
            pcm=(.65*np.sin(2*np.pi*90*t)*np.exp(-(t % .5)/.045)*32767).astype('<i2')
            with wave.open(str(path),'wb') as out:
                out.setparams((1,2,SAMPLE_RATE,0,'NONE','not compressed'));out.writeframes(pcm.tobytes())
            output=BytesIO()
            stream_techno_overlay(output,path,os.environ['FFMPEG_BINARY'],2,320,120,320,
                                  find_font(),effect='mix',beat_style='bars')
            frames=np.frombuffer(output.getvalue(),np.uint8).reshape(60,120,320,4)
            history=np.zeros(2048,np.float32);packets=[]
            for i in range(60):
                history[:-1470]=history[1470:];history[-1470:]=pcm[i*1470:(i+1)*1470]/32768.
                packets.append(history.tolist())
            script="""
const fs=require('fs'),vm=require('vm');global.AuraSpectrum=require('./web/spectrum.js');
global.VeedStylesCore=require('./web/veed_styles_core.js');
global.window={VeedStylesCore:global.VeedStylesCore};global.performance={now:()=>0};
vm.runInThisContext(fs.readFileSync('./web/techno_preset.js','utf8'));
const p=new window.TechnoVisualizerPreset();
const ctx=new Proxy({}, {get:()=>()=>{},set:()=>true});
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map((samples,i)=>{
 p.render(ctx,{width:320,height:120},[],null,{effect:'mix',beatStyle:'bars',elapsed:i/30,
   analysis:AuraSpectrum.analyzePCM(samples)});
 return Math.round(p.kickPulse*255);
})));
"""
            result=subprocess.run(['node','-e',script],input=json.dumps(packets),text=True,
                                  capture_output=True,cwd=ROOT,check=True)
            np.testing.assert_allclose(json.loads(result.stdout),frames[:,0,0,1],atol=1)

    def test_pcm_fft_and_bands_match_export(self):
        detector = BeatSpectrum(transient=False)
        packets, expected = [], []
        for frame in range(60):
            t = (np.arange(1470) + frame * 1470) / SAMPLE_RATE
            samples = (.65*np.sin(2*np.pi*90*t)*np.exp(-(t % .5)/.045)
                       + .03*np.sin(2*np.pi*650*t)).astype(np.float32)
            values = detector.update(samples, 1)
            mags = np.abs(np.fft.rfft(detector.history*detector.window))*detector.window_scale
            expected.append({'bands': values.tolist(), 'magnitudes': mags.tolist()})
            packets.append(detector.history.tolist())
        script = """
const fs=require('fs'),Spectrum=require('./web/spectrum.js');
const s=new Spectrum(44100,30,false);
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(p=>{
 const a=Spectrum.analyzePCM(p);
 return {bands:Array.from(s.update(a.magnitudes,a.rms,1)),magnitudes:Array.from(a.magnitudes)};
})));
"""
        result = subprocess.run(['node','-e',script], input=json.dumps(packets),
                                text=True,capture_output=True,cwd=ROOT,check=True)
        for actual, reference in zip(json.loads(result.stdout), expected):
            np.testing.assert_allclose(actual['magnitudes'], reference['magnitudes'], atol=1e-6)
            np.testing.assert_allclose(actual['bands'], reference['bands'], atol=1e-5)

    @unittest.skipUnless(os.environ.get('FFMPEG_BINARY'), 'FFmpeg required')
    def test_veed_rgba_pulse_markers_and_core_parity(self):
        # 1. Cross-check JS VeedStylesCore vs Python veed_styles_core 1:1 exact output
        core_script = """
const Core = require('./web/veed_styles_core.js');
const colors = ['#39FF14', '#FF0040', '#000000', '#FFFFFF', '#808080', '#123456'];
const styles = ['classic', 'bars', 'veed_formation', 'veed_formation_circle', 'veed_ripple_wave', 'veed_formation_thin_aligned', 'veed_formation_aligned'];
const dims = [[1920, 1080], [1280, 720]];
const palettes = Object.fromEntries(colors.map(c => [c, Core.deriveVeedPalette(c)]));
const geometries = {};
for (const s of styles) {
  for (const [w, h] of dims) {
    geometries[`${s}:${w}x${h}`] = Core.overlayGeometryForStyle(s, w, h);
  }
}
const math = {
  compress: [0, 0.5, 0.75, 1.0, 2.0].map(v => Core.softKneeCompress(v, 0.75, 2.0)),
  smooth30: Core.smoothFactor(0.62, 30),
  smooth24: Core.smoothFactor(0.62, 24),
  phase: [0, 1, 15, 29].map(f => Core.framePhase(f, 24, 1.3)),
};
console.log(JSON.stringify({palettes, geometries, math}));
"""
        js_out = json.loads(subprocess.run(
            ['node', '-e', core_script], text=True, capture_output=True, cwd=ROOT, check=True
        ).stdout)

        for hex_c in ('#39FF14', '#FF0040', '#000000', '#FFFFFF', '#808080', '#123456'):
            py_pal = derive_veed_palette(hex_c)
            js_pal = js_out['palettes'][hex_c]
            for stop in ('primary', 'tintLight', 'complement', 'triadA', 'triadB', 'triadC', 'glow'):
                self.assertEqual(list(py_pal[stop]), js_pal['rgb'][stop], (hex_c, stop))
                self.assertEqual(py_pal['hex'][stop], js_pal[stop], (hex_c, stop))

        for s in ('classic', 'bars', 'veed_formation', 'veed_formation_circle', 'veed_ripple_wave',
                  'veed_formation_thin_aligned', 'veed_formation_aligned'):
            for w, h in ((1920, 1080), (1280, 720)):
                py_g = overlay_geometry_for_style(s, w, h)
                js_g = js_out['geometries'][f'{s}:{w}x{h}']
                self.assertEqual(
                    (py_g.hud_x, py_g.hud_y, py_g.hud_w, py_g.hud_h,
                     py_g.pipe_w, py_g.pipe_h, py_g.overlay_x, py_g.overlay_y,
                     py_g.compact_bottom, py_g.pixel_format, py_g.is_circular),
                    (js_g['hudX'], js_g['hudY'], js_g['hudW'], js_g['hudH'],
                     js_g['pipeW'], js_g['pipeH'], js_g['overlayX'], js_g['overlayY'],
                     js_g['compactBottom'], js_g['pixelFormat'], js_g['isCircular']),
                    (s, w, h),
                )

        for v, js_v in zip((0, 0.5, 0.75, 1.0, 2.0), js_out['math']['compress']):
            self.assertAlmostEqual(soft_knee_compress(v, 0.75, 2.0), js_v, places=9)
        self.assertAlmostEqual(smooth_factor(0.62, 30), js_out['math']['smooth30'], places=9)
        self.assertAlmostEqual(smooth_factor(0.62, 24), js_out['math']['smooth24'], places=9)
        for f, js_p in zip((0, 1, 15, 29), js_out['math']['phase']):
            self.assertAlmostEqual(frame_phase(f, 24, 1.3), js_p, places=9)

        # 2. Verify (0,0) green-channel pulse marker and alpha==0 in RGBA mode for strip and circular VEED styles
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'beat_veed.wav'
            t = np.arange(SAMPLE_RATE * 2) / SAMPLE_RATE
            pcm = (.65 * np.sin(2 * np.pi * 90 * t) * np.exp(-(t % .5) / .045) * 32767).astype('<i2')
            with wave.open(str(path), 'wb') as out:
                out.setparams((1, 2, SAMPLE_RATE, 0, 'NONE', 'not compressed'))
                out.writeframes(pcm.tobytes())

            history = np.zeros(2048, np.float32)
            packets = []
            for i in range(60):
                history[:-1470] = history[1470:]
                history[-1470:] = pcm[i * 1470:(i + 1) * 1470] / 32768.0
                packets.append(history.tolist())

            for style in ('veed_formation_thin_aligned', 'veed_formation_circle'):
                output = BytesIO()
                stream_techno_overlay(output, path, os.environ['FFMPEG_BINARY'], 2, 320, 120, 320,
                                      find_font(), effect='mix', beat_style=style)
                frames = np.frombuffer(output.getvalue(), np.uint8).reshape(60, 120, 320, 4)
                self.assertTrue(np.all(frames[:, 0, 0, 3] == 0), style)

                script = f"""
const fs=require('fs'),vm=require('vm');global.AuraSpectrum=require('./web/spectrum.js');
global.VeedStylesCore=require('./web/veed_styles_core.js');
global.window={{VeedStylesCore:global.VeedStylesCore}};global.performance={{now:()=>0}};
vm.runInThisContext(fs.readFileSync('./web/techno_preset.js','utf8'));
const p=new window.TechnoVisualizerPreset();
const ctx=new Proxy({{}}, {{get:()=>()=>{{}},set:()=>true}});
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map((samples,i)=>{{
 p.render(ctx,{{width:320,height:120}},[],null,{{effect:'mix',beatStyle:'{style}',elapsed:i/30,
   analysis:AuraSpectrum.analyzePCM(samples)}});
 return Math.round(p.kickPulse*255);
}})));
"""
                result = subprocess.run(['node', '-e', script], input=json.dumps(packets), text=True,
                                        capture_output=True, cwd=ROOT, check=True)
                np.testing.assert_allclose(json.loads(result.stdout), frames[:, 0, 0, 1], atol=1)
