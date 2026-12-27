import math,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from visual import choose_windows
class VisualSelectionTests(unittest.TestCase):
    def test_short_adapts_and_covers(self):
        rows=choose_windows(44.7,30,3,[.01]*90,[.1]*90,[.4]*90)
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0][0],0)
        self.assertAlmostEqual(rows[-1][1],44.7)
        for a,b in zip(rows,rows[1:]):self.assertAlmostEqual(a[1],b[0])
    def test_below_five_seconds(self):
        rows=choose_windows(3.1,30,3,[],[],[])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][:2],(0,3.1))
    def test_static_silent_video(self):
        rows=choose_windows(180,20,3,[0.]*360,[],[.5]*360)
        self.assertEqual(len(rows),3)
        self.assertTrue(all(b-a==20 for a,b,_ in rows))
        self.assertTrue(all(x[1]<=y[0] for x,y in zip(rows,rows[1:])))
    def test_motion_activity(self):
        motion=[.01]*240
        for i in range(140,180):motion[i]=.12
        rows=choose_windows(120,20,2,motion,[0.]*240,[.5]*240)
        self.assertEqual(len(rows),2)
        self.assertTrue(any(min(b,90)-max(a,70)>=19 for a,b,_ in rows))
    def test_audio_only_activity(self):
        energy=[.01]*240
        for i in range(40,80):energy[i]=.7
        rows=choose_windows(120,20,2,[0.]*240,energy,[.5]*240)
        self.assertEqual(len(rows),2)
        self.assertTrue(any(min(b,40)-max(a,20)>=19 for a,b,_ in rows))
    def test_maximum_count_only_when_feasible(self):
        rows=choose_windows(8,30,20,[0.]*16,[0.]*16,[.5]*16)
        self.assertEqual(len(rows),1)
if __name__=="__main__":unittest.main()
