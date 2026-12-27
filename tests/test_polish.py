import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from clip import select, build
from polish import ass_captions, smart_crop, estimated_words, semantic_weights

ROWS=[(0,4,"How can you save time?"),(4.2,10,"Use a checklist before starting."),
      (15,20,"Why test small?"),(20.2,26,"Check a known answer first.")]

class PolishTests(unittest.TestCase):
    def test_semantic_and_scores(self):
        details={}
        with patch("clip.semantic_weights",return_value=[.9,.9,.1,.1]):
            clips,ranking=select(ROWS,26,10,2,"semantic",details,lambda _:None)
        self.assertIn("embeddings",ranking)
        self.assertEqual(len(clips),2)
        self.assertGreaterEqual(len(details),2)
        self.assertTrue(all("score" in v for v in details.values()))
    def test_semantic_unavailable(self):
        logs=[]
        with patch("clip.semantic_weights",side_effect=ImportError):
            clips,ranking=select(ROWS,26,10,2,"semantic",log=logs.append)
        self.assertEqual(len(clips),2)
        self.assertNotIn("embeddings",ranking)
        self.assertTrue(any("unavailable" in x for x in logs))
    def test_word_timing_and_escape(self):
        ass=ass_captions([(10,13,"Not used")],10,12,[(10.2,10.7,"{Hello}"),(10.8,11.0,"world")])
        self.assertIn("0:00:00.20,0:00:00.70",ass)
        self.assertIn("Hello",ass)
        self.assertNotIn("{Hello}",ass)
        self.assertNotIn("Not used",ass)
    def test_estimated_word_intervals(self):
        self.assertEqual(list(estimated_words([(2,4,"one two")])),[(2,3,"one"),(3,4,"two")])
    def test_smart_crop(self):
        self.assertEqual(smart_crop([]),"")
        crop=smart_crop([(0,.3),(2,.7)])
        self.assertIn("ih*9/16",crop)
        self.assertIn("clip(iw*",crop)
    def test_validate_preset(self):
        with self.assertRaises(ValueError): build("none","exports",preset="invalid")

if __name__=="__main__": unittest.main()
