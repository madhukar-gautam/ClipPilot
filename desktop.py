import tkinter as tk
from tkinter import ttk,filedialog
from pathlib import Path
from threading import Thread
from queue import Queue
from clip import build
import os, subprocess, sys
root=tk.Tk()
root.title('ClipPilot  /  Local video editor')
root.minsize(700,760)
frame=ttk.Frame(root,padding=24)
frame.pack(fill='both',expand=True)
frame.columnconfigure(1,weight=1)
ttk.Label(frame,text='Create vertical shorts',font=('Arial',20,'bold')).grid(row=0,column=0,columnspan=3,sticky='w',pady=12)
paths=[]
def browse(i):
    f=filedialog.askdirectory() if i==2 else filedialog.askopenfilename()
    if f:
        paths[i].set(f)
        if i==0: paths[1].set('')
for i,text in enumerate(['Video','SRT captions','Output folder']):
    paths.append(tk.StringVar(value=str(Path.home()/'ClipPilot') if i==2 else ''))
    ttk.Label(frame,text=text).grid(row=i+1,column=0,sticky='w')
    ttk.Entry(frame,textvariable=paths[i]).grid(row=i+1,column=1,sticky='ew',padx=10,pady=6)
    ttk.Button(frame,text='Choose',command=lambda i=i:browse(i)).grid(row=i+1,column=2)
mode=tk.StringVar(value='speech'); framing=tk.StringVar(value='full')
ttk.Label(frame,text='Mode (visual = music / no captions)').grid(row=4,column=0,sticky='w')
ttk.Combobox(frame,textvariable=mode,values=('speech','visual'),state='readonly').grid(row=4,column=1,sticky='ew')
ttk.Label(frame,text='Framing').grid(row=5,column=0,sticky='w')
ttk.Combobox(frame,textvariable=framing,values=('full','close-center','close-left','close-right','smart'),state='readonly').grid(row=5,column=1,sticky='ew')
ai=tk.BooleanVar(value=True)
ttk.Checkbutton(frame,text='Use local Whisper when SRT is empty (first run downloads model)',variable=ai).grid(row=6,column=0,columnspan=3,sticky='w',pady=10)
seconds=tk.StringVar(value='30'); count=tk.StringVar(value='3')
for i,(name,var) in enumerate([('Seconds per clip',seconds),('Max clips',count)]):
    ttk.Label(frame,text=name).grid(row=7+i,column=0,sticky='w')
    ttk.Entry(frame,textvariable=var,width=9).grid(row=7+i,column=1,sticky='w',padx=10,pady=4)
ranker=tk.StringVar(value='standard'); style=tk.StringVar(value='highlight'); preset=tk.StringVar(value='custom'); norm=tk.BooleanVar(value=True)
for j,(label,var,values) in enumerate([
    ('Highlight ranking',ranker,('standard','semantic')),
    ('Caption style',style,('classic','highlight','none')),
    ('Platform preset',preset,('custom','tiktok','reels','shorts'))]):
    ttk.Label(frame,text=label).grid(row=9+j,column=0,sticky='w')
    ttk.Combobox(frame,textvariable=var,values=values,state='readonly').grid(row=9+j,column=1,sticky='ew')
ttk.Checkbutton(frame,text='Normalize audio for short-form playback',variable=norm).grid(row=12,column=0,columnspan=3,sticky='w',pady=8)
ttk.Label(frame,text='Semantic / smart framing: optional requirements-pro.txt; safe fallback if unavailable.').grid(row=13,column=0,columnspan=3,sticky='w')
events=Queue()
last_folder=None
def open_results():
    if not last_folder: return
    if sys.platform=='win32': os.startfile(last_folder)
    else: subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(last_folder)])
def demo():
    for i,ext in enumerate(['mp4','srt']): paths[i].set(str(Path(__file__).resolve().parent/'example'/('talk.'+ext)))
    seconds.set('14'); count.set('3'); mode.set('speech'); framing.set('full')
def start():
    args=[v.get() for v in paths]+[seconds.get(),count.get(),ai.get(),mode.get(),framing.get(),ranker.get(),style.get(),preset.get(),norm.get()]
    go.config(state='disabled')
    box.delete('1.0','end')
    def work():
        v,s,o,t,n,w,m,f,r,c,p,z=args
        try:
            result=build(v,o,s,int(t),int(n),w,events.put,mode=m,framing=f,ranker=r,caption_style=c,preset=p,normalize=z)
            events.put(result)
        except Exception as e: events.put('Error — '+str(e))
        finally: events.put(None)
    Thread(target=work).start()
def poll():
    global last_folder
    while not events.empty():
        msg=events.get()
        if msg is None: go.config(state='normal')
        elif isinstance(msg,Path):
            last_folder=msg; folder_button.config(state='normal'); box.insert('end',f'Output: {msg}\n')
        else: box.insert('end',msg+'\n'); box.see('end')
    root.after(200,poll)
ttk.Button(frame,text='Load demo',command=demo).grid(row=14,column=0,pady=12)
go=ttk.Button(frame,text='Export clips',command=start)
go.grid(row=14,column=2)
folder_button=ttk.Button(frame,text="Open output",command=open_results,state="disabled")
folder_button.grid(row=14,column=1)
box=tk.Text(frame,height=8,width=58,wrap='word',bg='#101637',fg='#91efdf',padx=10,pady=10)
box.grid(row=15,column=0,columnspan=3,sticky='nsew')
frame.rowconfigure(15,weight=1)
poll()
root.mainloop()
