"""A local-only browser interface. There is no cloud service or remote upload."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import threading
import time
from urllib.parse import urlsplit
import webbrowser
from clip import build, VERSION, FRAMINGS, RANKERS, CAPTION_STYLES, PRESETS

ROOT = Path(__file__).resolve().parent
JOB_ID = re.compile(r"^[a-f0-9]{24}$")
UPLOAD_LIMIT = 2 * 1024**3
CAPTION_LIMIT = 20 * 1024**2


def make_server(out, port):
    out = Path(out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    jobs, lock = {}, threading.RLock()
    token = secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def respond(self, code, value):
            data = json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(data)
        def allowed(self, write=False):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.respond(403,{"error":"Use the local ClipPilot URL."});return False
            if write and self.headers.get("X-ClipPilot-Token") != token:
                self.respond(403,{"error":"Session expired. Reload ClipPilot."});return False
            if write and self.headers.get("Origin") not in (None, f"http://127.0.0.1:{self.server.server_port}"):
                self.respond(403,{"error":"Invalid origin."});return False
            return True
        def send_file(self, path, mime, download=False):
            if not path.is_file():
                self.respond(404,{"error":"File unavailable."});return
            size=path.stat().st_size
            start,end=0,size-1
            partial=False
            header=self.headers.get("Range")
            if header and mime=="video/mp4":
                r=re.fullmatch(r"bytes=(\d*)-(\d*)",header)
                if not r or not (r[1] or r[2]):
                    self.send_response(416);self.send_header("Content-Range",f"bytes */{size}");self.end_headers();return
                if r[1]:
                    start=int(r[1]);end=min(size-1,int(r[2])) if r[2] else size-1
                else:
                    start=max(0,size-int(r[2]))
                if start>end or start>=size:
                    self.send_response(416);self.send_header("Content-Range",f"bytes */{size}");self.end_headers();return
                partial=True
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(end-start+1))
            self.send_header("X-Content-Type-Options","nosniff")
            if mime=="video/mp4":self.send_header("Accept-Ranges","bytes")
            if partial:self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
            if download:self.send_header("Content-Disposition",f'attachment; filename="{path.name}"')
            self.end_headers()
            with path.open("rb") as f:
                f.seek(start);left=end-start+1
                try:
                    while left:
                        block=f.read(min(left,1024**2))
                        if not block:break
                        self.wfile.write(block);left-=len(block)
                except (BrokenPipeError,ConnectionResetError): pass
        def do_GET(self):
            if not self.allowed():return
            path=urlsplit(self.path).path
            if path=="/":
                data=(ROOT/"web/index.html").read_text(encoding="utf-8").replace("__TOKEN__",token).replace("__VERSION__",VERSION).encode()
                self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8")
                self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store")
                self.send_header("X-Frame-Options","DENY");self.send_header("Referrer-Policy","no-referrer")
                self.send_header("Content-Security-Policy","default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; media-src 'self'; frame-ancestors 'none'")
                self.end_headers();self.wfile.write(data);return
            parts=path.strip("/").split("/")
            if len(parts)>=3 and parts[:2]==["api","jobs"] and JOB_ID.fullmatch(parts[2]):
                with lock:
                    job=jobs.get(parts[2])
                    if not job:
                        self.respond(404,{"error":"Unknown session."});return
                    if len(parts)==3:
                        self.respond(200,{k:job[k] for k in ("state","logs","clips","error")});return
                    if len(parts)==4 and job["state"]=="complete" and re.fullmatch(r"clip-\d\d\.(mp4|srt)|review\.json",parts[3]):
                        file=Path(job["folder"])/parts[3]
                    else:
                        self.respond(404,{"error":"Unknown output."});return
                mime={"mp4":"video/mp4","srt":"text/plain; charset=utf-8","json":"application/json"}[file.suffix[1:]]
                self.send_file(file,mime,download=(file.suffix!=".mp4" or "download=1" in self.path));return
            self.respond(404,{"error":"Not found."})
        def read_json(self):
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=8192:raise ValueError("Invalid request length.")
            return json.loads(self.rfile.read(n))
        def do_POST(self):
            if not self.allowed(True):return
            parts=urlsplit(self.path).path.strip("/").split("/")
            try:
                if parts==["api","jobs"]:
                    with lock:
                        if any(j["state"] in ("uploading","running") for j in jobs.values()):
                            self.respond(409,{"error":"Finish or cancel the current job first."});return
                        jid=secrets.token_hex(12)
                        tmp=out/(".input-"+jid);tmp.mkdir()
                        jobs[jid]={"input":tmp,"state":"uploading","logs":[],"clips":[],"error":None,
                                   "video":None,"srt":None}
                    self.respond(201,{"id":jid});return
                if len(parts)!=4 or parts[:2]!=["api","jobs"] or not JOB_ID.fullmatch(parts[2]):
                    self.respond(404,{"error":"Not found."});return
                jid,route=parts[2:]
                with lock:
                    job=jobs.get(jid)
                    if not job or job["state"]!="uploading":
                        self.respond(409,{"error":"No active upload."});return
                    if route=="cancel":
                        job["state"]="cancelled"
                        shutil.rmtree(job["input"],ignore_errors=True)
                        self.respond(200,{"ok":True});return
                    if route in ("video","srt"):
                        size=int(self.headers.get("Content-Length","0"))
                        limit=UPLOAD_LIMIT if route=="video" else CAPTION_LIMIT
                        if not 0<size<=limit:
                            raise ValueError("Video limit is 2 GB; captions limit is 20 MB.")
                        file=job["input"]/("source.media" if route=="video" else "source.srt")
                        part=file.with_suffix(".part")
                        with part.open("wb") as f:
                            left=size
                            while left:
                                block=self.rfile.read(min(left,1024**2))
                                if not block:raise ValueError("Upload interrupted.")
                                f.write(block);left-=len(block)
                        part.replace(file)
                        job[route]=file
                        self.respond(200,{"ok":True});return
                    if route!="start":
                        self.respond(404,{"error":"Not found."});return
                    params=self.read_json()
                    demo=params.get("demo") is True
                    video=ROOT/"example/talk.mp4" if demo else job["video"]
                    srt=ROOT/"example/talk.srt" if demo else job["srt"]
                    if not video:raise ValueError("Choose a video.")
                    target=int(params.get("target",30));count=int(params.get("count",3));quality=params.get("quality","720p")
                    mode="speech" if demo else params.get("mode","speech")
                    framing=params.get("framing","full")
                    ranker=params.get("ranker","standard"); caption_style=params.get("caption_style","classic")
                    preset=params.get("preset","custom"); normalize=params.get("normalize") is True
                    if ranker not in RANKERS or caption_style not in CAPTION_STYLES or preset not in PRESETS:
                        raise ValueError("Choose valid polish options.")
                    if mode not in ("speech","visual") or framing not in FRAMINGS:
                        raise ValueError("Choose a valid clip mode and framing.")
                    if mode=="visual":srt=None
                    transcribe=(mode=="speech" and not srt and params.get("transcribe") is True)
                    if mode=="speech" and not srt and not transcribe:
                        raise ValueError("Choose captions, automatic speech recognition, or Music / Visual mode.")
                    if not 5<=target<=120 or not 1<=count<=20 or quality not in ("720p","1080p"):
                        raise ValueError("Check clip duration, count and quality.")
                    job["state"]="running"
                    def log(msg):
                        with lock: job["logs"].append(str(msg)[0:500])
                    def worker():
                        try:
                            folder=build(video,out,srt=srt,target=target,count=count,transcribe=transcribe,quality=quality,log=log,mode=mode,framing=framing,ranker=ranker,caption_style=caption_style,normalize=normalize,preset=preset)
                            clips=json.loads((folder/"review.json").read_text(encoding="utf-8"))
                            with lock: job.update(state="complete",clips=clips,folder=folder)
                        except Exception as exc:
                            with lock: job.update(state="error",error=str(exc)[:2000])
                        finally:
                            shutil.rmtree(job["input"],ignore_errors=True)
                    threading.Thread(target=worker,daemon=True).start()
                self.respond(202,{"ok":True})
            except (ValueError,OSError,TypeError,AttributeError) as exc:
                self.respond(400,{"error":str(exc)[:400]})
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    return server


if __name__=="__main__":
    p=argparse.ArgumentParser(description="Run ClipPilot on this computer only")
    p.add_argument("--out",default=str(Path.home()/"ClipPilot"/"exports"))
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--no-browser",action="store_true")
    args=p.parse_args()
    server=make_server(args.out,args.port)
    url=f"http://127.0.0.1:{server.server_port}/"
    print(f"ClipPilot: {url}\nExports: {Path(args.out).expanduser().resolve()}\nPress Ctrl+C to stop.",flush=True)
    if not args.no_browser: webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
