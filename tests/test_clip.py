import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from clip import read_srt, captions, select, stamp, build
class ClipTests(unittest.TestCase):
    def test_timestamp(self):
        self.assertEqual(stamp(3601.234),"01:00:01,234")
    def test_srt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"a.srt";p.write_text("1\n00:00:00,000 --> 00:00:05,000\n<b>First idea.</b>\n")
            self.assertEqual(read_srt(p),[(0,5,"First idea.")])
    def test_srt_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"a.srt";p.write_text("bad")
            with self.assertRaises(ValueError): read_srt(p)
    def test_clip_relative_captions(self):
        self.assertIn("00:00:00,000 --> 00:00:03,000",captions([(4,8,"Words in caption.")],5,9))
    def test_rank_no_overlap(self):
        rows=[(0,4,"How can you save time?"),(4.2,10,"Use a checklist before starting."),(15,20,"Why test small?"),(20.2,26,"Check a known answer first.")]
        result,_=select(rows,26,10,2)
        self.assertEqual(len(result),2)
        self.assertTrue(result[0][1]<=result[1][0] or result[1][1]<=result[0][0])
    def test_discourage_filler(self):
        rows=[(0,4,"Welcome back! What is the secret?"),(4,11,"Like and subscribe. Thanks for watching."),(15,20,"How can you save time?"),(20.2,26,"Use a checklist before starting.")]
        result,_=select(rows,26,10,1)
        self.assertGreaterEqual(result[0][0],15)
    def test_parameters(self):
        with self.assertRaises(ValueError):build("missing.mp4","exports",target=0)
if __name__=="__main__": unittest.main()
