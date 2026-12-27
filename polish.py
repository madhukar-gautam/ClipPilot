"""Local presentation helpers. Heavy models are optional and never receive video remotely."""
import math
from pathlib import Path
import re

CAPTION_STYLES = {"classic", "highlight", "none"}
RANKERS = {"standard", "semantic"}
PRESETS = {"custom", "tiktok", "reels", "shorts"}


def semantic_weights(rows):
    """Multilingual sentence embeddings, scored against the whole source topic."""
    import numpy as np
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", device="cpu", trust_remote_code=False)
    vectors = model.encode([r[2] for r in rows], batch_size=32,
                           normalize_embeddings=True, show_progress_bar=False)
    center = vectors.mean(axis=0)
    norm = np.linalg.norm(center)
    similarity = vectors @ (center / norm) if norm > 1e-8 else np.zeros(len(rows))
    return np.clip((similarity + 1) / 2, 0, 1).tolist()


def estimated_words(rows):
    for a, b, text in rows:
        words = text.split()
        for i, word in enumerate(words):
            yield a+(b-a)*i/len(words), a+(b-a)*(i+1)/len(words), word


def ass_timestamp(t):
    cs = max(0, round(100*t))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def ass_captions(rows, start, end, words=None):
    """Timed groups of <=4 words, active word highlighted; SRT uses estimates."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Arial,46,&H00FFFFFF,&H0000D9FF,&H00141414,&H90000000,-1,0,0,0,100,100,0,0,1,4,1,2,75,75,240,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    items = [(max(a,start)-start,min(b,end)-start,
              re.sub(r"[{}\\]", "", w.strip())) for a,b,w in
             (words if words else estimated_words(rows)) if b>start and a<end and b>a]
    items = sorted((a,b,w) for a,b,w in items if b-a>=.02 and w)
    groups = []
    group = []
    for item in items:
        if group and (len(group)>=4 or item[0]-group[-1][1]>.6 or sum(len(w) for _,_,w in group)+len(item[2])>29):
            groups.append(group); group=[]
        group.append(item)
    if group: groups.append(group)
    events=[]
    for group in groups:
        for i,(a,b,_) in enumerate(group):
            b=min(b,group[i+1][0]) if i+1<len(group) else b
            if b-a<.02: continue
            text=" ".join(r"{\c&H00D9FF&}"+w+r"{\c&HFFFFFF&}" if j==i else w for j,(_,_,w) in enumerate(group))
            events.append(f"Dialogue: 0,{ass_timestamp(a)},{ass_timestamp(b)},Main,,0,0,0,,{text}")
    return header+"\n".join(events)+"\n"


def face_path(video, start, end, log=print):
    """Follow the largest clearly visible face with smoothing, not active-speaker identification."""
    try:
        import cv2
    except ImportError:
        log("Smart framing needs OpenCV (requirements-pro.txt). Using full scene.")
        return []
    detector=cv2.CascadeClassifier(str(Path(cv2.data.haarcascades)/"haarcascade_frontalface_default.xml"))
    if detector.empty():
        log("Face detector unavailable. Using full scene.")
        return []
    cap=cv2.VideoCapture(str(video))
    if not cap.isOpened():
        cap.release()
        log("Face analysis could not open source. Using full scene.")
        return []
    tracks=[]
    try:
        # Decode at most two frames per second within the chosen segment.
        for i in range(max(1,math.ceil((end-start)*2))):
            t=i/2
            cap.set(cv2.CAP_PROP_POS_MSEC,(start+t)*1000)
            ok, frame=cap.read()
            if not ok: continue
            h,w=frame.shape[:2]
            resized=cv2.resize(frame,(min(w,480),max(1,round(h*min(w,480)/w))))
            gray=cv2.cvtColor(resized,cv2.COLOR_BGR2GRAY)
            faces=detector.detectMultiScale(gray,scaleFactor=1.12,minNeighbors=5,minSize=(24,24))
            if len(faces)==0: continue
            x,y,fw,fh=max(faces,key=lambda f:f[2]*f[3])
            # Avoid tight cropping several comparably prominent people.
            if sum(f[2]*f[3]>=.65*fw*fh for f in faces)>1: continue
            center=(x+fw/2)/resized.shape[1]
            tracks.append((t,float(center)))
    finally:
        cap.release()
    if len(tracks)<max(2,math.ceil((end-start)*2*.45)):
        log("No consistently dominant face. Using full scene.")
        return []
    # Reject wide abrupt jumps (e.g. cut or ambiguous faces). Hold crop stable.
    smoothed=[]
    for t,x in tracks:
        if smoothed: x=.65*smoothed[-1][1]+.35*x
        smoothed.append((t,x))
    return smoothed


def smart_crop(path):
    """Generate a bounded horizontal crop expression with at most 20 keyframes."""
    if not path: return ""
    step=max(1,math.ceil(len(path)/20))
    nodes=path[::step]
    if nodes[-1]!=path[-1]: nodes.append(path[-1])
    expr=f"{nodes[-1][1]:.5f}"
    for (a,x),(b,y) in reversed(list(zip(nodes,nodes[1:]))):
        expr=f"if(lt(t,{b:.3f}),{x:.5f}+({y-x:.5f})*clip((t-{a:.3f})/{max(.001,b-a):.3f},0,1),{expr})"
    return f"crop=w='trunc(min(iw,ih*9/16)/2)*2':h=ih:x='clip(iw*({expr})-ow/2,0,iw-ow)':y=0,"
