import sys, unittest, types
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from clip import transcribe_video

class TranscriptionFallbackTests(unittest.TestCase):
    def setup_mocks(self, result, level=1000):
        model=types.SimpleNamespace(transcribe=unittest.mock.Mock(side_effect=result))
        module=types.SimpleNamespace(WhisperModel=unittest.mock.Mock(return_value=model))
        process=types.SimpleNamespace(returncode=0,stdout=np.full(16000,level,dtype="<i2").tobytes(),stderr=b"")
        return model,module,process
    def test_retry_and_gain(self):
        info=types.SimpleNamespace(language="en")
        seg=types.SimpleNamespace(words=[],start=.1,end=.9,text="An example.")
        model,module,process=self.setup_mocks([(iter([]),info),(iter([seg]),info)],level=500)
        with patch.dict(sys.modules,{"faster_whisper":module}),patch("clip.subprocess.run",return_value=process):
            self.assertEqual(transcribe_video("test.mp4",log=lambda _:None),[(.1,.9,"An example.")])
        calls=model.transcribe.call_args_list
        self.assertEqual([c.kwargs["vad_filter"] for c in calls],[True,False])
        self.assertGreater(np.max(np.abs(calls[1].args[0])),np.max(np.abs(calls[0].args[0])))
    def test_both_attempts_empty(self):
        info=types.SimpleNamespace(language="en")
        model,module,process=self.setup_mocks([(iter([]),info),(iter([]),info)])
        with patch.dict(sys.modules,{"faster_whisper":module}),patch("clip.subprocess.run",return_value=process):
            with self.assertRaisesRegex(ValueError,"No spoken captions were recognized after two attempts"):
                transcribe_video("test.mp4",log=lambda _:None)
        self.assertEqual(model.transcribe.call_count,2)
    def test_silent_audio_stops_before_model(self):
        model,module,process=self.setup_mocks([],level=0)
        with patch.dict(sys.modules,{"faster_whisper":module}),patch("clip.subprocess.run",return_value=process):
            with self.assertRaisesRegex(ValueError,"effectively silent"):
                transcribe_video("test.mp4",log=lambda _:None)
        module.WhisperModel.assert_not_called()
    def test_normal_audio_no_retry(self):
        info=types.SimpleNamespace(language="en")
        seg=types.SimpleNamespace(words=[],start=.1,end=.9,text="Test.")
        model,module,process=self.setup_mocks([(iter([seg]),info)])
        with patch.dict(sys.modules,{"faster_whisper":module}),patch("clip.subprocess.run",return_value=process):
            self.assertEqual(transcribe_video("test.mp4",log=lambda _:None),[(.1,.9,"Test.")])
        self.assertEqual(model.transcribe.call_count,1)
if __name__=="__main__":unittest.main()
