from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from config import find_font, get_layout
from intro_animator import generate_intro_frames
from layout_builder import build_layout
from web_server import Settings


class IndependentTextPositionsTests(unittest.TestCase):
    def test_each_line_moves_independently_and_intro_settles_at_same_position(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / 'source.png'
            Image.new('RGB', (1920, 1080), 'black').save(image)
            font = find_font()
            layout = get_layout('youtube')

            def positions(path, card_only=False):
                with Image.open(path) as opened:
                    pixels = np.asarray(opened.convert('RGB'))
                if not card_only:
                    pixels = pixels[layout.card_y:layout.card_y+layout.card_h,
                                    layout.card_x:layout.card_x+layout.card_w]
                # Exclude the frame border; detect red title and white subtitle.
                pixels = pixels[100:700, 20:-20]
                red = (pixels[:,:,0]>220)&(pixels[:,:,1]<60)&(pixels[:,:,2]<60)
                white = (pixels.min(axis=2)>240)
                return (int(np.where(red)[0].min()), int(np.where(white)[0].min()))

            paths = []
            for name, main_y, sub_y in [('base',0,0),('main',-50,0),('sub',0,60),('both',-50,60)]:
                work = root/name
                work.mkdir()
                paths.append(build_layout(image,work,font,(255,0,0),style='youtube',heading='',
                                          brand='MAIN',subtitle='SUB',show_timeline_bar=False,
                                          title_offset_y=main_y,subtitle_offset_y=sub_y))
            baseline, main, sub, both = map(positions, paths)
            self.assertEqual(main, (baseline[0]-50, baseline[1]))
            self.assertEqual(sub, (baseline[0], baseline[1]+60))
            self.assertEqual(both, (baseline[0]-50, baseline[1]+60))
            frames=generate_intro_frames(root/'both/intro_card_clean.png',root/'both',font,
                                         'MAIN','SUB','',(255,0,0),'right',60,
                                         show_bar=False,show_times=False,title_offset_y=-50,subtitle_offset_y=60)
            # Direct drawtext and the tightly cropped glyph differ by a pixel
            # when centering an odd-height glyph; the chosen offsets must agree.
            for actual, expected in zip(positions(frames/'frame_059.png',True), both):
                self.assertLessEqual(abs(actual-expected),1)

    def test_offsets_survive_settings_validation(self):
        values=Settings(title_offset_y=-100,subtitle_offset_y=120).model_dump()
        self.assertEqual((values['title_offset_y'],values['subtitle_offset_y']),(-100,120))


if __name__ == '__main__':
    unittest.main()
