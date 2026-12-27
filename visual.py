"""Local, dependency-free visual/audio activity analysis for non-speech videos."""
from array import array
from bisect import bisect_right
import math
import subprocess
import sys

RANKING = "Visual motion + source audio activity (heuristic)"
STEP = 0.5
FRAME_SIZE = 96 * 54


def _ffmpeg(*args):
    proc = subprocess.run(["ffmpeg","-nostdin","-v","error",*map(str,args)],
                          capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1200:])
    return proc.stdout


def measure(video, duration, has_audio):
    """Half-second bins: frame difference, relative audio RMS, and brightness."""
    raw = _ffmpeg("-i",video,"-map","0:v:0","-an","-vf",
        "fps=2,scale=96:54:force_original_aspect_ratio=decrease,pad=96:54:(ow-iw)/2:(oh-ih)/2,format=gray",
        "-pix_fmt","gray","-f","rawvideo","-")
    frames = [raw[i:i+FRAME_SIZE] for i in range(0,len(raw)-FRAME_SIZE+1,FRAME_SIZE)]
    if not frames:
        raise ValueError("No video frames could be analyzed.")
    motion = [0.0]
    for a,b in zip(frames,frames[1:]):
        motion.append(sum(abs(x-y) for x,y in zip(a,b))/(255*FRAME_SIZE))
    bright = [sum(f)/(255*FRAME_SIZE) for f in frames]
    energy = []
    if has_audio:
        pcm = _ffmpeg("-i",video,"-map","0:a:0","-vn","-ac","1","-ar","4000","-f","s16le","-")
        samples = array("h");samples.frombytes(pcm)
        if sys.byteorder != "little":samples.byteswap()
        size = 2000
        for i in range(0,len(samples),size):
            chunk=samples[i:i+size]
            energy.append(math.sqrt(sum(x*x for x in chunk)/max(1,len(chunk)))/32768)
    bins = max(1,math.ceil(duration/STEP))
    def pad(x,fill=0.0):
        return (x+[fill]*bins)[:bins]
    return pad(motion),pad(energy),pad(bright,bright[-1])


def _scale(values):
    if not values:return []
    ordered=sorted(values)
    cap=ordered[min(len(ordered)-1,int(.9*len(ordered)))]
    if cap<1e-5:return [0.0]*len(values)
    return [min(1.0,v/cap) for v in values]


def choose_windows(duration, target, count, motion, energy, bright):
    """Return nonoverlapping intervals and descriptive selection reasons.

    For a short recording, distribute the requested clips across the recording.
    For a longer one, maximize activity across fixed-length nonoverlapping
    windows. The motion metric is frame difference, not semantic AI.
    """
    if duration<=0 or count<1 or target<=0:
        raise ValueError("Invalid clip selection parameters.")
    if duration<5:
        return [(0.0,duration,"Full short source")]
    n = min(count,max(1,int(duration//5)))
    length=min(float(target),duration/n)
    m,e=_scale(motion),_scale(energy)
    bins=max(1,math.ceil(duration/STEP))
    def at(x,i):return x[min(max(0,i),len(x)-1)] if x else 0
    values=[]
    for i in range(bins):
        # Moderate changes and audio energy indicate activity; darkness and
        # abrupt global changes are weak signals and should not dominate.
        movement=at(m,i)
        if at(motion,i)>.27:movement*=.65
        light=at(bright,i)
        score=.66*movement+.30*at(e,i)+.04*min(1,light/.15)
        if light<.035:score*=.25
        values.append(score)
    prefix=[0.]
    for v in values:prefix.append(prefix[-1]+v)
    def average(a,b):
        x=min(bins-1,max(0,int(a/STEP)))
        y=max(x+1,min(bins,math.ceil(b/STEP)))
        return (prefix[y]-prefix[x])/(y-x)
    def boundary(t):
        i=round(t/STEP)
        # Prefer a quiet or visually steady point, or a strong cut, over
        # an arbitrary cut in the middle of motion.
        return .45*(1-at(e,i))+.35*(1-at(m,i))+.2*float(at(motion,i)>.27)

    if duration <= n*target*1.12:
        result=[];start=0.0;ideal=duration/n
        for i in range(1,n):
            wanted=i*ideal
            span=min(1.5,ideal*.10)
            lo=max(start+5,wanted-span)
            hi=min(duration-5*(n-i),wanted+span)
            candidates=[wanted]
            if hi>=lo:
                candidates += [k*STEP for k in range(math.ceil(lo/STEP),math.floor(hi/STEP)+1)]
            # Keep clips feasible, even very short input near 5s each.
            candidates=[x for x in candidates if start+5-1e-7<=x<=duration-5*(n-i)+1e-7]
            end=max(candidates or [wanted],key=lambda x:boundary(x)-.35*abs(x-wanted)/max(span,.1))
            result.append((start,end,f"Visual highlight {i} · source coverage"))
            start=end
        result.append((start,duration,f"Visual highlight {n} · source coverage"))
        return result

    # Fixed-length candidate windows. Dynamic programming picks the highest
    # total activity for the requested number of non-overlapping windows.
    length=min(float(target),duration/n)
    last=max(0,duration-length)
    starts=sorted(set([round(i*STEP,4) for i in range(int(last/STEP)+1)]+[last]))
    ends=[a+length for a in starts]
    prev=[bisect_right(ends,a+1e-7,0,i)-1 for i,a in enumerate(starts)]
    weights=[average(a,b)+.07*(boundary(a)+boundary(b)) for a,b in zip(starts,ends)]
    dp=[[0.0]*(len(starts)+1)]
    for k in range(1,n+1):
        row=[-math.inf]*(len(starts)+1)
        for i in range(1,len(starts)+1):
            take=weights[i-1]+dp[k-1][prev[i-1]+1]
            row[i]=max(row[i-1],take)
        dp.append(row)
    k=n
    while k and not math.isfinite(dp[k][-1]):k-=1
    selected=[];i=len(starts)
    while k and i:
        if dp[k][i] > dp[k][i-1]+1e-9:
            selected.append((starts[i-1],ends[i-1]))
            i=prev[i-1]+1;k-=1
        else:i-=1
    selected.sort()
    return [(a,min(duration,b),f"Visual highlight {i+1} · activity score {average(a,b):.2f}")
            for i,(a,b) in enumerate(selected)]


def select_visual(video, duration, target, count, has_audio, log=print):
    log("Analyzing visual motion and source audio activity. No speech model required.")
    motion,energy,bright=measure(video,duration,has_audio)
    result=choose_windows(duration,target,count,motion,energy,bright)
    if result and duration < target*count:
        log(f"Short source ({duration:.1f}s): adapting duration to fit {len(result)} non-overlapping clips.")
    return result,RANKING
