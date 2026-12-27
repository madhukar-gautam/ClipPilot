"""ClipPilot local-first engine. Python 3.10+ and FFmpeg."""
import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

VERSION = "0.4.0-dev"
from polish import CAPTION_STYLES, RANKERS, PRESETS, ass_captions, face_path, smart_crop, semantic_weights
RANKING = "Transcript relevance and sentence-boundary heuristics"
MODES = {"720p": (720, 1280), "1080p": (1080, 1920)}
FRAMINGS = {"full", "close-center", "close-left", "close-right", "smart"}


def run(*args, cwd=None):
    proc = subprocess.run([str(x) for x in args], cwd=cwd, capture_output=True,
                          text=True, errors="replace")
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip()[-2200:] or "Media command failed")
    return proc.stdout


def stamp(t):
    sec, ms = divmod(max(0, round(1000*t)), 1000)
    h, sec = divmod(sec, 3600)
    m, sec = divmod(sec, 60)
    return f"{h:02}:{m:02}:{sec:02},{ms:03}"


def read_srt(path):
    def sec(value):
        h, m, s = value.replace(",", ".").split(":")
        return int(h)*3600 + int(m)*60 + float(s)
    rows = []
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8-sig").strip()):
        match = re.search(r"(\d+:\d+:\d+[.,]\d+)\s*-->\s*(\d+:\d+:\d+[.,]\d+).*?\n(.+)", block, re.S)
        if match:
            a, b = (sec(v) for v in match.groups()[:2])
            line = clean(match[3])
            if b > a and line:
                rows.append((a, b, line))
    if not rows:
        raise ValueError("No valid timed captions in SRT.")
    return sorted(rows)


def clean(text):
    return " ".join(re.sub(r"<[^>]*>|[{}\\]", "", text).split())


def captions(rows, start, end):
    items = []
    for a, b, line in rows:
        if b <= start or a >= end:
            continue
        words = line.split()
        n = max(1, math.ceil(len(words)/7))
        for i in range(n):
            x = max(start, a + (b-a)*i/n)
            y = min(end, a + (b-a)*(i+1)/n)
            if y-x < .025:
                continue
            text = " ".join(words[i*len(words)//n:(i+1)*len(words)//n])
            items.append(f"{len(items)+1}\n{stamp(x-start)} --> {stamp(y-start)}\n{text}\n")
    return "\n".join(items)


def transcribe_video(video, model="base", language=None, log=print, word_output=None):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Automatic captions require faster-whisper. Install requirements-ai.txt or supply an SRT.") from exc
    log("Checking audio for speech…")
    try:
        # Decode via the required FFmpeg binary; this also avoids PyAV version drift.
        import numpy as np
        decoded = subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(video),
                                  "-map","0:a:0","-ar","16000","-ac","1","-f","s16le","-"],
                                 capture_output=True)
        if decoded.returncode:
            raise RuntimeError(decoded.stderr.decode(errors="replace")[-1200:])
        audio = np.frombuffer(decoded.stdout,dtype="<i2").astype(np.float32) / 32768.0
        if not len(audio):
            raise ValueError("No audio samples were decoded from the first audio track.")
        peak = float(np.max(np.abs(audio)))
        if peak < .0001:
            raise ValueError("The first audio track is effectively silent. Use Music / Visual mode for silent footage, or provide timed captions for speech.")
        log(f"Audio decoded: {len(audio)/16000:.1f} seconds, peak {20*math.log10(peak):.1f} dBFS.")
        log("Loading local speech model (first run may download model files).")
        recognizer = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=4)

        def recognize(samples, use_vad):
            segments, info = recognizer.transcribe(samples, language=language,
                vad_filter=use_vad, word_timestamps=True, beam_size=5,
                condition_on_previous_text=False)
            rows, words, timed = [], [], []
            def flush():
                if words:
                    line = clean("".join(w.word for w in words))
                    if line and words[-1].end > words[0].start:
                        rows.append((words[0].start, words[-1].end, line))
                    words.clear()
            for seg in segments:
                if seg.words:
                    for w in seg.words:
                        if w.start is None or w.end is None:
                            continue
                        if words and w.start-words[-1].end > 1.2:
                            flush()
                        words.append(w)
                        timed.append((w.start,w.end,w.word))
                        if re.search(r"[.!?][\"']?$", w.word.strip()) or len(words) >= 32:
                            flush()
                else:
                    flush()
                    if seg.end > seg.start and clean(seg.text):
                        rows.append((seg.start, seg.end, clean(seg.text)))
            flush()
            return rows, info, timed

        rows, info, timed = recognize(audio, True)
        if not rows:
            log("No speech cues after voice filtering. Retrying with voice filtering disabled.")
            # Recover quiet speech if practical; the original audio is unchanged.
            if peak < .12:
                gain = min(20.0, .6/peak)
                audio = np.clip(audio*gain, -1.0, 1.0)
                log(f"Quiet audio: applying {gain:.1f}× gain to recognition only.")
            rows, info, timed = recognize(audio, False)
            if rows:
                log("Fallback produced captions. Carefully review accuracy, particularly if music or noise is present.")
        if not rows:
            raise ValueError("No spoken captions were recognized after two attempts. If the video contains only music or visuals, automatic speech clipping cannot select moments. Choose Music / Visual mode for performances, or try a clear spoken video or matching SRT.")
        log(f"Transcription completed: {len(rows)} cues, detected language {info.language}.")
        if word_output is not None: word_output.extend(timed)
        return rows
    except ValueError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Speech recognition unavailable: {exc}. You can use a matching SRT instead.") from exc


def is_end(text):
    return bool(re.search(r"[.!?][\"']?$", text.strip()))


HOOK = re.compile(r"^(why|how|what|when|the (?:biggest|key|real|most important)|here(?:'s| is) (?:how|why|the)|never|stop|imagine|one (?:way|mistake|thing)|for example|a practical)\b", re.I)
FILLER = re.compile(r"\b(welcome back|hello everyone|thanks for (?:watching|joining)|like and subscribe|sponsor(?:ed)?|before we begin|can you hear me|testing (?:the |my )?mic|audio check|let me check|next slide|we'll be right back|housekeeping|brief pause|moving on|bear with me|can you see (?:my|the) screen|goodbye)\b", re.I)
DEPENDENT = re.compile(r"^(and|but|so|then|also|because|therefore|which|as i (?:said|mentioned)|like i said|that means|this means|it does|those|they)\b", re.I)
VALUE = re.compile(r"\b(example|instead|because|result|solution|reason|use|avoid|measure|check|calculate|compare|means|reduces?|improves?|saves?|step|cost|risk|benefit|\d+)\b", re.I)


def relevance_weights(rows):
    weights = [.5]*len(rows)
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        import numpy as np
        x = TfidfVectorizer(stop_words="english", max_features=12000).fit_transform([r[2] for r in rows])
        sim = cosine_similarity(x, np.asarray(x.mean(axis=0))).ravel()
        weights = list(sim/max(.001, sim.max()))
    except (ImportError, ValueError):
        pass
    return weights


def select(rows, duration, target, count, ranker="standard", details=None, log=print):
    """Rank nonoverlapping, approximately target-length sequences of caption cues."""
    weights = relevance_weights(rows)
    ranking = RANKING
    if ranker == "semantic":
        try:
            log("Loading optional local multilingual semantic model (first run may download files).")
            weights = semantic_weights(rows)
            ranking = "Local sentence embeddings + hook, context and boundary heuristics"
        except Exception as exc:
            log(f"Semantic model unavailable ({type(exc).__name__}); using standard transcript ranking.")
    candidates = []
    for i, (start, _, first) in enumerate(rows):
        if i and not is_end(rows[i-1][2]) and start - rows[i-1][1] < 1.5:
            continue
        spoken = 0
        words = 0
        relevance = 0
        filler = 0
        value = 0
        for j in range(i, len(rows)):
            a, b, last = rows[j]
            if j > i and a-rows[j-1][1] > 3:
                break
            length = b-start
            if length > target*1.35 and j > i:
                break
            # Long individual cues cannot be safely cut midway. Skip them.
            if length > max(target*1.35, target+5):
                break
            spoken += b-a
            words += len(last.split())
            relevance += weights[j]
            filler += bool(FILLER.search(last))
            value += min(3, len(VALUE.findall(last)))
            if length < min(duration, target)*.57:
                continue
            if j+1 < len(rows) and not is_end(last) and rows[j+1][0]-b < 1.5:
                continue
            n = j-i+1
            hook = bool(HOOK.search(first))
            score = (1.8*hook + 1.0*relevance/n + .8*min(1,spoken/length)
                     + .6*min(1,words/max(.1,length)/2.4)
                     + .75*is_end(last) + .75*min(2,value/n)
                     - 2.5*abs(length-target)/target
                     - 3.3*filler/n - 1.2*bool(DEPENDENT.search(first)))
            if last.rstrip().endswith("?"):
                score -= 2
            if FILLER.search(first):
                score -= 1.5
            if j+1 < len(rows) and HOOK.search(rows[j+1][2]):
                score += .4
            candidates.append((float(score), start, b, first))
    chosen = []
    for score, a, b, title in sorted(candidates, reverse=True):
        if score < .25:
            continue
        if all(a >= y or b <= x for x,y,_ in chosen):
            chosen.append((a,b,title))
            if details is not None:
                details[(a,b)] = {"score": round(score, 2), "score_type": "ranking points (not a virality probability)", "reason": "Hook and topic relevance, complete boundaries, information density and pacing"}
            if len(chosen) >= count:
                break
    return chosen, ranking


def build(video, out, srt=None, target=30, count=3, transcribe=False, log=print,
          quality="720p", model="base", language=None, mode="speech", framing="full", ranker="standard", caption_style="classic", normalize=False, preset="custom"):
    video, out = Path(video).resolve(), Path(out).resolve()
    if preset not in PRESETS or caption_style not in CAPTION_STYLES or ranker not in RANKERS:
        raise ValueError("Choose a supported preset, caption style and ranking method.")
    if preset != "custom":
        quality = "1080p"
    if not 5 <= target <= 120 or not 1 <= count <= 20:
        raise ValueError("Use 5–120 seconds and 1–20 clips.")
    if quality not in MODES:
        raise ValueError("Choose 720p or 1080p.")
    if mode not in ("speech","visual"):
        raise ValueError("Choose speech or music/visual mode.")
    if framing not in FRAMINGS:
        raise ValueError("Choose a supported framing option.")
    if not video.is_file():
        raise ValueError("Choose a video first.")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError("Install FFmpeg and ffprobe on PATH.")
    info = json.loads(run("ffprobe","-v","error","-show_format","-show_streams","-of","json",video))
    streams = info["streams"]
    vs = next((s for s in streams if s["codec_type"]=="video"), None)
    audio = next((s for s in streams if s["codec_type"]=="audio"), None)
    if not vs:
        raise ValueError("A video track is required.")
    if mode=="speech" and not audio:
        raise ValueError("An audio track is required for speech clips. Try Music / Visual mode instead.")
    def length(s):
        try:
            d = float(s.get("duration", info["format"]["duration"]))
        except (ValueError, TypeError, KeyError):
            d = float(info["format"]["duration"])
        return d
    duration = min(length(vs), length(audio)) if mode=="speech" else length(vs)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Cannot determine playable video duration.")
    rows, timed, details = [], [], {}
    if mode=="visual":
        from visual import select_visual
        chosen, ranking = select_visual(video,duration,target,count,audio is not None,log)
    else:
        if srt:
            rows = read_srt(srt)
        elif transcribe:
            rows = transcribe_video(video, model, language, log, word_output=timed)
        else:
            raise ValueError("Select an SRT file or enable automatic transcription, or choose Music / Visual mode.")
        rows = sorted((max(0,a),min(b,duration),line) for a,b,line in rows
                      if 0 <= a < duration and b > a and line)
        if not rows:
            raise ValueError("No captions overlap the playable audio and video. Try Music / Visual mode.")
        chosen, ranking = select(rows,duration,target,count,ranker,details,log)
    if not chosen:
        raise ValueError("No complete candidate clips at this duration. Try a shorter target or Music / Visual mode.")
    out.mkdir(exist_ok=True,parents=True)
    folder = Path(tempfile.mkdtemp(prefix="shorts-", dir=out))
    manifest = []
    width, height = MODES[quality]
    log(f"Selected {len(chosen)} clips. {ranking}.")
    if len(chosen) < count:
        log(f"Returned fewer than {count} clips to avoid weak or overlapping segments.")
    for i,(a,b,title) in enumerate(chosen,1):
        name = f"clip-{i:02}"
        log(f"Exporting {i}/{len(chosen)} · {stamp(a)} · {title[:75]}")
        has_captions = mode=="speech"
        if has_captions:
            (folder/(name+".srt")).write_text(captions(rows,a,b),encoding="utf-8")
        crop = ""
        actual_framing=framing
        if framing=="smart":
            crop=smart_crop(face_path(video,a,b,log))
            if not crop: actual_framing="full"
        elif framing!="full":
            factor={"close-left":0, "close-center":.5, "close-right":1}[framing]
            crop=f"crop=w='trunc(min(iw,ih*4/3)/2)*2':h=ih:x='(iw-ow)*{factor}':y=0,"
        graph = ("[0:v]split[bg][fg];[bg]scale=270:480:force_original_aspect_ratio=increase,"
                 f"crop=270:480,boxblur=16:2,eq=brightness=-0.24,scale={width}:{height},setsar=1[base];"
                 f"[fg]{crop}scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[pic];"
                 "[base][pic]overlay=(W-w)/2:(H-h)/2:shortest=1")
        if has_captions and caption_style == "highlight":
            (folder/(name+".ass")).write_text(ass_captions(rows,a,b,timed),encoding="utf-8")
            graph += f",subtitles={name}.ass"
        elif has_captions and caption_style == "classic":
            graph += f",subtitles={name}.srt:force_style='Fontname=Arial,Fontsize=12,Bold=1,Outline=2,Shadow=0,MarginV=52,MarginL=14,MarginR=14'"
        graph += "[v]"
        audio_args=[]
        if audio is not None:
            audio_args=["-map","0:a:0"]
            filters=[]
            if normalize:
                filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
            if mode=="visual":
                fade=min(.1,(b-a)/5)
                if not normalize: filters.append("volume=-1dB")
                filters += [f"afade=t=in:st=0:d={fade:.4f}",f"afade=t=out:st={b-a-fade:.4f}:d={fade:.4f}"]
            if filters: audio_args += ["-af",",".join(filters)]
            if normalize: audio_args += ["-ar","48000"]
            audio_args += ["-c:a","aac","-b:a","160k" if mode=="visual" else "128k"]
        try:
            run("ffmpeg","-nostdin","-v","error","-ss",str(a),"-i",video,"-t",str(b-a),
                "-filter_complex_threads","2","-filter_complex",graph,"-map","[v]",*audio_args,
                "-map_metadata","-1","-map_chapters","-1","-c:v","libx264","-threads","4",
                "-preset","veryfast","-crf","22" if mode=="visual" else "20","-pix_fmt","yuv420p",
                "-movflags","+faststart",name+".mp4",cwd=folder)
        except Exception:
            # A partially generated file should never appear as a finished clip.
            (folder/(name+".mp4")).unlink(missing_ok=True)
            raise
        manifest.append(dict(file=name+".mp4",start=round(a,3),end=round(b,3),
                             opening=title,ranking=ranking,quality=quality,mode=mode,framing=framing,
                             captions=has_captions,audio=audio is not None, actual_framing=actual_framing,
                             caption_style=caption_style if has_captions else "none",
                             caption_timing=("whisper-word" if timed else "estimated-from-srt") if has_captions else None,
                             normalized=bool(normalize and audio is not None),preset=preset,
                             **details.get((a,b),{})))
    (folder/"review.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    log("Complete. Review the clips before sharing.")
    return folder


if __name__=="__main__":
    p=argparse.ArgumentParser(description="ClipPilot: local speech and visual highlight clips")
    p.add_argument("video"); p.add_argument("--out",default="exports")
    p.add_argument("--srt"); p.add_argument("--transcribe",action="store_true")
    p.add_argument("--target",type=int,default=30); p.add_argument("--count",type=int,default=3)
    p.add_argument("--quality",choices=MODES,default="720p")
    p.add_argument("--model",default="base"); p.add_argument("--language")
    p.add_argument("--mode",choices=("speech","visual"),default="speech")
    p.add_argument("--framing",choices=sorted(FRAMINGS),default="full")
    p.add_argument("--ranker",choices=sorted(RANKERS),default="standard")
    p.add_argument("--caption-style",choices=sorted(CAPTION_STYLES),default="classic")
    p.add_argument("--normalize",action="store_true")
    p.add_argument("--preset",choices=sorted(PRESETS),default="custom")
    try:
        print(build(**vars(p.parse_args())))
    except (ValueError, RuntimeError, OSError) as exc:
        p.exit(2, f"ClipPilot: {exc}\n")
