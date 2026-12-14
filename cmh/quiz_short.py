import os,json,base64,subprocess,random,wave,argparse,sys
from pathlib import Path
from datetime import datetime,timezone
import numpy as np

ROOT=Path(__file__).resolve().parent
WORK=Path("work_quiz_short"); WORK.mkdir(exist_ok=True)
W,H=1080,1920
REV="fb652a96e508091045890dae5bb99fe511facbcf"
def run(c): subprocess.run([str(x) for x in c],check=True)
def card(path,kind,q=None,num=None,highlight=None):
 scene={"kind":kind}
 if kind=="question":
  scene.update({"title":"ഇന്നത്തെ ബൈബിൾ ക്വിസ്","question":q["question"],"options":q["options"],"labels":["എ","ബി","സി","ഡി"]})
 elif kind=="option":
  scene.update({"kind":"question","title":"ഇന്നത്തെ ബൈബിൾ ക്വിസ്","question":q["question"],"options":q["options"],"labels":["എ","ബി","സി","ഡി"],"highlight":int(highlight)})
 elif kind=="prompt":
  scene.update({"title":"നിങ്ങളുടെ ഉത്തരം മനസ്സിൽ തീരുമാനിക്കൂ","comment":"കമന്റിൽ എഴുതൂ"})
 elif kind=="count":
  scene.update({"title":"ഉത്തരം കമന്റിൽ എഴുതൂ","number":int(num)})
 elif kind=="answer":
  scene.update({"title":"ശരിയായ ഉത്തരം","answer":q["options"][q["answer_index"]],"reference":q["reference"]})
 else:
  scene.update({"outro_question":"നിങ്ങളുടെ ഉത്തരം ശരിയായിരുന്നോ?","comment":"കമന്റിൽ അറിയിക്കൂ","subscribe":"സബ്സ്ക്രൈബ് ചെയ്യൂ","brand":"CHRISTIAN MELODY HUB"})
 scene_path=Path(path).with_suffix(".json"); scene_path.write_text(json.dumps(scene,ensure_ascii=False),encoding="utf-8")
 if os.name=="nt":
  run(["powershell.exe","-NoProfile","-STA","-ExecutionPolicy","Bypass","-File",ROOT/"render_card.ps1","-SceneFile",scene_path.resolve(),"-OutputFile",Path(path).resolve()])
 else:
  run([sys.executable,ROOT/"render_card.py","--scene",scene_path.resolve(),"--output",Path(path).resolve()])
 if not Path(path).is_file(): raise RuntimeError(f"Windows card renderer did not create image: {path}")
class Voice:
 def __init__(self):
  from huggingface_hub import HfFolder
  from transformers import AutoModel
  local_ref=os.getenv("VOICE_REFERENCE_PATH","").strip()
  if local_ref:
   src=Path(local_ref)
   if not src.is_absolute(): src=ROOT.parent/src
   if not src.is_file(): raise RuntimeError(f"Voice reference file not found: {src}")
  else:
   raw=os.getenv("VOICE_REFERENCE_BASE64","")+os.getenv("VOICE_REFERENCE_BASE64_2","")
   b="".join(raw.split()); b+="="*((-len(b))%4)
   if not b: raise RuntimeError("Set VOICE_REFERENCE_PATH for local runs or provide the configured voice-reference secret.")
   src=WORK/"voice_ref_source.bin"; src.write_bytes(base64.b64decode(b))
  self.ref=WORK/"voice_ref.wav"
  run(["ffmpeg","-y","-loglevel","error","-i",src,"-ac","1","-ar","24000","-af","dynaudnorm","-c:a","pcm_s16le",self.ref])
  self.ref_text=os.getenv("VOICE_REFERENCE_TEXT","").strip()
  if not self.ref_text: raise RuntimeError("VOICE_REFERENCE_TEXT is missing; use the exact transcript for the existing voice reference.")
  token=os.getenv("HF_TOKEN","").strip()
  if not token and not HfFolder.get_token(): raise RuntimeError("Hugging Face is not logged in. Run `hf auth login` after accepting IndicF5 access.")
  self.model=AutoModel.from_pretrained("ai4bharat/IndicF5",trust_remote_code=True,revision=REV)
  if os.name=="nt":
   import soundfile as sf,torch,torchaudio
   def soundfile_load(path,*a,**kw):
    samples,sr=sf.read(str(path),dtype="float32",always_2d=True)
    return torch.from_numpy(samples.T.copy()),sr
   torchaudio.load=soundfile_load
   print("Windows reference audio loader: SoundFile",flush=True)
  import inspect
  g=inspect.unwrap(type(self.model).forward).__globals__; original=g.get("infer_process")
  if not callable(original): raise RuntimeError("IndicF5 infer_process hook unavailable")
  def tuned(*a,**kw): kw["nfe_step"]=int(os.getenv("NFE_STEPS","32")); return original(*a,**kw)
  g["infer_process"]=tuned
  print("IndicF5 cloned voice ready",flush=True)
 def speak(self,text,out):
  import soundfile as sf
  a=self.model(text,ref_audio_path=str(self.ref),ref_text=self.ref_text)
  if getattr(a,"dtype",None)==np.int16: a=a.astype(np.float32)/32768
  sf.write(str(out),np.asarray(a,dtype=np.float32).flatten(),24000)
  # Slow the cloned narration slightly without lowering pitch.
  slowed=out.with_name(out.stem+"_slower.wav")
  speed=float(os.getenv("VOICE_SPEED","0.82"))
  run(["ffmpeg","-y","-loglevel","error","-i",out,"-filter:a",f"atempo={speed}",slowed])
  slowed.replace(out)
  duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(out)]))
  print(f"Applied natural speech pacing: {speed:.2f}x; duration={duration:.2f}s",flush=True)
  return duration
def music(duration,out):
 sr=24000; n=int(sr*duration); t=np.arange(n)/sr; a=np.zeros(n,dtype=np.float32)
 chords=[(130.81,164.81,196),(110,130.81,164.81),(146.83,174.61,220),(98,123.47,146.83)]
 for k,start in enumerate(range(0,n,12*sr)):
  end=min(n,start+12*sr); z=t[start:end]-t[start]
  a[start:end]=.035*sum(np.sin(2*np.pi*f*z) for f in chords[k%4])/3*np.minimum(1,z/2)*np.minimum(1,(duration-z)/2)
 with wave.open(str(out),"wb") as w:
  w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.tanh(a)*32767).astype("<i2").tobytes())
def clip(img,aud,out,dur):
 run(["ffmpeg","-y","-loglevel","error","-loop","1","-i",img,"-i",aud,"-af","apad=pad_dur=10","-t",str(dur),"-vf","scale=1080:1920,format=yuv420p","-r","30","-c:v","libx264","-preset","veryfast","-ac","1","-ar","24000","-c:a","pcm_s16le","-shortest",out])
def duration_of(path):
 return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(path)]))
def make_video(q,v,reuse_audio=False):
 opts=q["options"]
 speech=[
  "നമസ്കാരം! ഇന്നത്തെ ബൈബിൾ ക്വിസിലേക്ക് സ്വാഗതം. "+q["question"],
  *[("എ","ബി","സി","ഡി")[i]+". "+x+"." for i,x in enumerate(opts)],
  "നിങ്ങളുടെ ഉത്തരം മനസ്സിൽ തീരുമാനിക്കൂ. കമന്റിൽ എഴുതാൻ മറക്കരുതേ.",
  "ശരിയായ ഉത്തരം "+["എ","ബി","സി","ഡി"][q["answer_index"]]+": "+opts[q["answer_index"]]+". വേദഭാഗം: "+q["reference"]+".",
  "നിങ്ങളുടെ ഉത്തരം ശരിയായിരുന്നോ? കമന്റിൽ അറിയിക്കൂ. ഇഷ്ടപ്പെട്ടെങ്കിൽ സബ്സ്ക്രൈബ് ചെയ്യൂ. നാളെ വീണ്ടും കാണാം."
 ]
 aud=[]; dur=[]
 for i,s in enumerate(speech):
  p=WORK/f"voice{i}.wav"
  if reuse_audio and p.is_file(): dur.append(duration_of(p))
  else:
   if v is None: raise RuntimeError(f"Narration voice{i} is missing and IndicF5 was not initialized.")
   dur.append(v.speak(s,p))
  aud.append(p)
 listing=[]
 def add_scene(kind,audio,length,num=None,highlight=None):
  ix=len(listing); image=WORK/f"scene{ix}.png"; card(image,kind,q,num,highlight)
  part=WORK/f"part{ix}.mkv"; clip(image,audio,part,length); listing.append(part)
 add_scene("question",aud[0],dur[0]+1.0)
 for i in range(4): add_scene("option",aud[i+1],dur[i+1]+2.0,highlight=i)
 add_scene("prompt",aud[5],dur[5])
 for n in (5,4,3,2,1):
  a=WORK/f"beep{n}.wav"; run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i",f"sine=frequency={650+n*30}:duration=1","-af","volume=0.07,afade=t=out:st=0.6:d=0.4",a])
  add_scene("count",a,1,num=n)
 add_scene("answer",aud[6],dur[6]+1.0)
 add_scene("outro",aud[7],dur[7])
 txt=WORK/"concat.txt"; txt.write_text("".join("file '"+str(x.resolve())+"'\n" for x in listing))
 base=WORK/"base.mkv"; run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",txt,"-c","copy",base])
 total=sum(dur)+1.0+4*2.0+5+1.0; m=WORK/"peaceful_music.wav"; music(total,m); final=WORK/"quiz_short.mp4"
 level=float(os.getenv("MUSIC_LEVEL","0.07")); gain=max(0.1,min(1.0,level/0.07))
 filt=f"[0:a]asplit=2[vraw][sc];[vraw]volume=2.0,acompressor=threshold=0.12:ratio=2.0:attack=15:release=180,alimiter=limit=0.88[v];[1:a]volume={gain*3.0}[m];[m][sc]sidechaincompress=threshold=0.025:ratio=8:attack=80:release=700[d];[v][d]amix=inputs=2:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
 run(["ffmpeg","-y","-loglevel","error","-i",base,"-i",m,"-filter_complex",filt,"-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","160k","-movflags","+faststart",final])
 return final
def question_for_run(bank,state,question_id=None):
 if question_id:
  for q in bank:
   if q["id"]==question_id: return q
  raise ValueError(f"Question id not found in quiz_bank.json: {question_id}")
 used=set(state.get("used_ids",[])); avail=[q for q in bank if q["id"] not in used]
 if not avail: avail=bank
 return random.choice(avail)
def load_local_settings():
 try:
  from dotenv import load_dotenv
 except ImportError:
  return
 load_dotenv(ROOT.parent/".env.local",override=False)
def local_main(question_id=None,reuse_audio=False):
 load_local_settings()
 bank=json.loads((ROOT/"quiz_bank.json").read_text(encoding="utf-8"))
 state=json.loads((ROOT/"quiz_state.json").read_text()) if (ROOT/"quiz_state.json").exists() else {"used_ids":[]}
 q=question_for_run(bank,state,question_id); print("Question selected:",q["id"],flush=True)
 if reuse_audio:
  missing=[i for i in range(8) if not (WORK/f"voice{i}.wav").is_file()]
  video=make_video(q,Voice() if missing else None,reuse_audio=True)
 else: video=make_video(q,Voice())
 print("LOCAL VIDEO READY (not uploaded):",video.resolve(),flush=True)
def upload_main():
 from google.oauth2.credentials import Credentials
 from googleapiclient.discovery import build
 from googleapiclient.http import MediaFileUpload
 load_local_settings()
 bank=json.loads((ROOT/"quiz_bank.json").read_text(encoding="utf-8"))
 state=json.loads((ROOT/"quiz_state.json").read_text()) if (ROOT/"quiz_state.json").exists() else {"used_ids":[]}
 used=set(state.get("used_ids",[]))
 q=question_for_run(bank,state); print("Question:",q["id"],q["question"],flush=True)
 video=make_video(q,Voice())
 creds=Credentials(None,refresh_token=os.environ["CMH_YOUTUBE_REFRESH_TOKEN"],token_uri="https://oauth2.googleapis.com/token",client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"])
 yt=build("youtube","v3",credentials=creds); expected=os.environ["CMH_YOUTUBE_CHANNEL_ID"].strip()
 ids=[x["id"] for x in yt.channels().list(part="id",mine=True).execute().get("items",[])]
 if expected not in ids: raise RuntimeError("YouTube token does not match configured channel")
 privacy=os.getenv("UPLOAD_PRIVACY","unlisted").lower()
 if privacy not in ("unlisted","public"): raise ValueError("Invalid upload privacy")
 desc=f"ഇന്നത്തെ ബൈബിൾ ക്വിസ്!\n\n{q['question']}\n\nശരിയായ ഉത്തരം: {q['options'][q['answer_index']]}\nവേദഭാഗം: {q['reference']}\n\nനിങ്ങളുടെ ഉത്തരം കമന്റിൽ എഴുതൂ. ദിവസവും പുതിയ ക്വിസിനായി Subscribe ചെയ്യൂ!\n\n#Shorts #BibleQuiz #MalayalamBible #MalayalamChristian #ChristianMelodyHub"
 body={"snippet":{"title":f"ബൈബിൾ ക്വിസ് | {q['title']} #Shorts"[:100],"description":desc,"tags":["Bible Quiz","Malayalam Bible","Malayalam Christian","Christian Melody Hub"],"categoryId":"22"},"status":{"privacyStatus":privacy,"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
 res=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(video),resumable=True,chunksize=-1)).execute()
 print(privacy.upper()+" UPLOAD: https://youtu.be/"+res["id"],flush=True)
 used.add(q["id"]); state["used_ids"]=sorted(used); state["last_uploaded_utc"]=datetime.now(timezone.utc).isoformat()
 (ROOT/"quiz_state.json").write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
def main():
 parser=argparse.ArgumentParser(description="Generate a Malayalam Bible Quiz Short.")
 mode=parser.add_mutually_exclusive_group(required=True)
 mode.add_argument("--local",action="store_true",help="render locally only; never connect to YouTube")
 mode.add_argument("--upload",action="store_true",help="use the existing YouTube upload workflow")
 parser.add_argument("--question-id",help="use this quiz_bank.json id (local mode only)")
 parser.add_argument("--reuse-audio",action="store_true",help="reuse local voice WAVs in local mode")
 args=parser.parse_args()
 if args.upload: upload_main()
 else: local_main(args.question_id,args.reuse_audio)
if __name__=="__main__": main()

