import json, subprocess, sys, wave
from pathlib import Path
root=Path(sys.argv[1] if len(sys.argv)>1 else "qa-generated").resolve()
root.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from clip import stamp
# Original synthetic educational talk. Gold regions are assigned before running either engine.
groups=[
("intro", [
"Hello everyone, welcome back. Thanks for joining this practice recording.",
"Before we begin, let me check the microphone and the picture.",
"Can you see my screen? I will wait while we switch to the next slide.",
"Testing the mic. I hope the volume is good. Let me check my notes.",
"Welcome back, this is just a recording check and some housekeeping."]),
("neutral", [
"We have several sections in this session. The first section is going to be fairly general.",
"The notebook on my desk has a green cover. There are a few pages with dates written on them.",
"I printed a blank sheet of paper this morning and placed it next to the notebook.",
"There is a window behind the chair and a plant standing in the corner of the room.",
"The subject of today's session is a few practical habits for ordinary projects."]),
("highlight-A", [
"How can you finish a project when every task seems urgent?",
"Put a limit of three active tasks on your board. Finish one before pulling another, even when a new idea arrives.",
"For example, if a report and a presentation are open, finish the report before starting a fourth document.",
"The limit reduces switching between tasks and gives you a clearer picture of what is actually done."]),
("neutral", [
"We are now in the second part of the recording. The next few pages contain general observations.",
"The board has several columns. The columns are arranged from left to right across the page.",
"The markers are blue, green, orange and purple. Some of them have thicker tips than the others.",
"The room is quiet. A clock is mounted on the wall and the desk is near the door.",
"I will turn over this sheet. There is another sheet of paper below it."]),
("distractor", [
"Welcome back! What is the secret? Stop everything! Never miss this tip!",
"Before we begin, the sponsor wants me to ask you to like and subscribe.",
"Can you hear me? Thanks for watching. We will be right back after this pause.",
"Let me check the microphone and the screen. Moving on to housekeeping now."]),
("highlight-B", [
"Why does checking your work once at the end often fail?",
"Instead, use a tiny example before doing a long calculation. Pick inputs whose answer you already know.",
"For example, divide twenty four by three. If your tool cannot return eight, do not trust it on a thousand rows.",
"A small test saves time because a failure is cheap to understand."]),
("neutral", [
"The next page is an empty table. There are two blank rows and an empty title.",
"The pen is beside the notebook. The cap is attached to the end of the pen.",
"We will walk through this practice sheet in a moment. It is only an illustration.",
"The lines are light gray and the heading is dark blue. The text uses a large font.",
"There is still some space left at the bottom of the page."]),
("highlight-C", [
"Here is the key to making handoffs easier for somebody else.",
"Write down the expected result, the first action, and how to tell that the action worked.",
"For example, tell a colleague to import the sample file, press run, and expect three output files.",
"The next person can resume without a meeting, and you can measure success instead of guessing."]),
("outro", [
"Thanks for watching this practice session. We have arrived at the final page.",
"Before we close, let me check that the recording is still running.",
"Like and subscribe if you are watching the practice channel. Goodbye everyone."])
]
def ff(*args):
 subprocess.run(["ffmpeg","-v","error","-y",*map(str,args)],check=True)
rows=[]; legend={}; pos=0.; wavs=[]
for g,(label,paragraphs) in enumerate(groups):
 begin=pos
 for idx,line in enumerate(paragraphs):
  p=root/f"seg-{g}-{idx}.wav"; txt=root/"line.txt";txt.write_text(line)
  voice="slt" if g%2==0 else "kal"
  ff("-f","lavfi","-i",f"flite=textfile={txt}:voice={voice}","-af","apad=pad_dur=0.30","-ar","16000","-ac","1",p)
  with wave.open(str(p)) as w: dt=w.getnframes()/w.getframerate()
  rows.append((pos,pos+dt-.30,line));pos+=dt
  wavs.append(p)
 # 3.5 second pause between topics (enables standalone candidates)
 p=root/f"pause-{g}.wav";ff("-f","lavfi","-i","anullsrc=r=16000:cl=mono","-t","3.5",p)
 wavs.append(p);legend[label]=[round(begin,3),round(pos,3)];pos+=3.5
lst=root/"concat.txt";lst.write_text("\n".join(f"file '{p}'" for p in wavs))
ff("-f","concat","-safe","0","-i",lst,"-c:a","pcm_s16le",root/"fixture.wav")
ff("-f","lavfi","-i",f"color=c=0x243b55:s=640x360:r=24:d={pos}","-i",root/"fixture.wav",
   "-vf","drawtext=text='CLIPPILOT  |  ORIGINAL SYNTHETIC QA':fontsize=19:fontcolor=white:x=(w-tw)/2:y=60,drawtext=text='WORKFLOW HABITS':fontsize=40:fontcolor=white:x=(w-tw)/2:y=(h-th)/2,drawtext=text='%{pts\\:hms}':fontsize=22:fontcolor=0x8DE4DF:x=(w-tw)/2:y=h-74",
   "-shortest","-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p","-c:a","aac",root/"fixture.mp4")
(root/"fixture.srt").write_text("\n".join(f"{i+1}\n{stamp(a)} --> {stamp(b)}\n{line}\n" for i,(a,b,line) in enumerate(rows)))
(root/"expected.json").write_text(json.dumps(legend,indent=2));print("total",pos);print(legend)
