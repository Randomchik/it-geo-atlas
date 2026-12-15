import base64
import sys
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contour import territories


class TerritoryTest(unittest.TestCase):
    def test_three_vertical_frames_form_one_rounded_native_stencil(self):
        frames = [dict(x=104, y=100+1200*i, width=1840, height=1040) for i in range(3)]
        result = territories(frames, '#d9e9df', '#3d866d')
        self.assertEqual(len(result), 1)
        (x,y,w,h), style = result[0]
        self.assertEqual((x,y,w,h), (19,35,2010,3570))
        self.assertIn('shape=stencil(', style)
        self.assertNotIn('image=', style)
        encoded = style.split('shape=stencil(',1)[1].split(')',1)[0]
        shape = ET.fromstring(zlib.decompress(base64.b64decode(encoded), -15))
        path = shape.find('./foreground/path')
        self.assertIsNotNone(path)
        self.assertGreaterEqual(len(path.findall('quad')), 8)
        self.assertGreaterEqual(len(path.findall('line')), 8)

    def test_distant_frames_remain_separate(self):
        frames = [dict(x=0,y=0,width=100,height=100), dict(x=1000,y=0,width=100,height=100)]
        self.assertEqual(len(territories(frames, '#fff', '#000')), 2)

    def test_empty_and_invalid_boxes(self):
        self.assertEqual(territories([], '#fff', '#000'), [])
        with self.assertRaises(ValueError):
            territories([dict(x=0,y=0,width=0,height=10)], '#fff', '#000')


if __name__ == '__main__':
    unittest.main()
