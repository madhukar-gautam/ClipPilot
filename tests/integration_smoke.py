"""Opt-in local FFmpeg/HTTP smoke test; no private media or speech model needed."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import make_server  # noqa: E402


def main():
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"{tool} must be on PATH")
    with tempfile.TemporaryDirectory(prefix="clippilot-smoke-") as td:
        root = Path(td)
        silent = root / "synthetic-silent.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
             "testsrc2=s=320x180:r=24:d=12", "-an", "-c:v", "libx264",
             "-preset", "veryfast", str(silent)], check=True)
        server = make_server(root / "exports", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f"http://127.0.0.1:{server.server_port}"

        def fetch(path, data=None, token=None, range_header=None):
            headers = {}
            if token:
                headers["X-ClipPilot-Token"] = token
            if range_header:
                headers["Range"] = range_header
            req = urllib.request.Request(base + path, data=data, headers=headers)
            with opener.open(req, timeout=60) as res:
                return res.read(), res.status

        def api(path, data=None, token=None):
            return json.loads(fetch(path, data, token)[0])

        try:
            html = fetch("/")[0].decode("utf-8")
            assert "Music / Visual" in html and "v0.4.0-dev" in html
            token = re.search(r'const token="([^"]+)"', html).group(1)
            try:
                api("/api/jobs", b"")
            except urllib.error.HTTPError as exc:
                assert exc.code == 403
            else:
                raise AssertionError("Missing token accepted")

            def process(mode, count, quality, source=None, demo=False, framing="full", polish=False):
                jid = api("/api/jobs", b"", token)["id"]
                path = "/api/jobs/" + jid
                if source:
                    api(path + "/video", source.read_bytes(), token)
                start = dict(demo=demo, target=14 if demo else 30,
                             count=count, mode=mode, quality=quality,
                             framing=framing, transcribe=False, caption_style="highlight" if polish else "classic", normalize=polish)
                resp = api(path + "/start", json.dumps(start).encode(), token)
                assert resp["ok"]
                for _ in range(180):
                    state = api(path)
                    if state["state"] == "complete":
                        break
                    if state["state"] == "error":
                        raise RuntimeError(state["error"])
                    time.sleep(1)
                else:
                    raise TimeoutError("Local export did not finish in time")
                assert len(state["clips"]) == count, state
                has_audio = demo or source == ROOT / "example/talk.mp4"
                expected_size = (720, 1280) if quality == "720p" else (1080, 1920)
                for clip in state["clips"]:
                    assert clip["mode"] == mode
                    assert clip["captions"] == (mode == "speech")
                    assert clip["audio"] == has_audio
                    assert clip["normalized"] == (polish and has_audio)
                    if polish and mode=="speech":
                        assert clip["caption_style"]=="highlight" and isinstance(clip["score"],float)
                    name = clip["file"]
                    video, status = fetch(path + "/" + name)
                    assert status == 200
                    sample = root / f"{jid}-{name}"
                    sample.write_bytes(video)
                    streams = json.loads(subprocess.check_output(
                        ["ffprobe", "-v", "error", "-show_streams", "-of",
                         "json", str(sample)]))["streams"]
                    stream = next(s for s in streams if s["codec_type"] == "video")
                    assert (stream["width"], stream["height"]) == expected_size
                    assert any(s["codec_type"] == "audio" for s in streams) == has_audio
                    subprocess.run(["ffmpeg", "-v", "error", "-i", str(sample),
                                    "-f", "null", "-"], check=True)
                    data, code = fetch(path + "/" + name, range_header="bytes=0-99")
                    assert code == 206 and len(data) == 100
                    caption_path = path + "/" + name.replace(".mp4", ".srt")
                    if mode == "speech":
                        assert fetch(caption_path)[0].strip()
                    else:
                        try:
                            fetch(caption_path)
                        except urllib.error.HTTPError as exc:
                            assert exc.code == 404
                        else:
                            raise AssertionError("Visual clip had unexpected SRT")
                manifest = api(path + "/review.json")
                assert manifest == state["clips"]
                print(f"PASS: {mode}, {count} clips, {quality}, audio={has_audio}")

            process("speech", 3, "720p", demo=True, polish=True)
            process("visual", 2, "720p", source=silent)
            process("visual", 2, "720p", source=ROOT / "example/talk.mp4",
                    framing="close-right")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
    print("All local smoke checks passed.")


if __name__ == "__main__":
    main()
