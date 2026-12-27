# v0.4 local acceptance checklist

This is a feature branch, not a published release. The base modes and old CLI
flags remain valid. No uploaded videos, models or dependencies are committed.

1. Activate your existing virtual environment and run
   `python -m unittest discover -s tests -v`.
2. Launch `python app.py` and use the supplied speech demo. Try active-word,
   classic and no burned-in captions. Check each exported portrait clip and its
   score, source timestamps, SRT and metadata.
3. Launch `python desktop.py`. Choose the demo, a platform preset, and export;
   the output button should open the generated folder.
4. Use a real long spoken recording you have permission to process. Enable
   Whisper, choose 30 seconds and 3–5 clips. Check opening hook, natural ending,
   non-overlap, caption timing and context without watching the full source.
5. Install `requirements-pro.txt` if testing optional semantic and smart modes.
   Initial model downloads can be sizable. Confirm the log reports semantic
   embeddings (not fallback). Compare the same footage with standard ranking.
   Use a single-person video with the person moving horizontally, plus a
   multiple-person scene; inspect for incorrect cropping and fallback.
6. Use Music / Visual mode on a non-speech recording. It must not produce speech
   captions and must preserve source audio. Silent input must remain silent.
7. Verify exported clip dimensions and A/V sync. With a platform preset,
   outputs should be 1080×1920, H.264/AAC if source audio exists. These presets
   are export formats, not automatic upload or a platform policy guarantee.

Do not push until the Windows acceptance checks are satisfactory. If semantic
or smart framing falls back, test the base functionality independently before
investigating the optional dependency.
