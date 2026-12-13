import os,json,base64,subprocess,random,wave
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT=Path(__file__).resolve().parent
WORK=Path("work_quiz_short"); WORK.mkdir(exist_ok=True)
W,H=1080,1920
REV="fb652a96e508091045890dae5bb99fe511facbcf"
def run(c): subprocess.run([str(x) for x in c],check=True)
def font(n):
 p="/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf"
 return ImageFont.truetype(p,n,layout_engine=ImageFont.Layout.RAQM)
def lines(d,s,f,width):
 out=[]; cur=""
 for word in s.split():
  t=(cur+" "+word).strip()
  if d.textbbox((0,0),t,font=f)[2]<=width or not cur: cur=t
  else: out.append(cur); cur=word
 if cur: out.append(cur)
 return out
def card(path,kind,q=None,num=None):
 im=Image.new("RGB",(W,H),(13,27,49)); d=ImageDraw.Draw(im)
 d.rounded_rectangle((45,55,W-45,H-55),radius=40,outline=(194,163,105),width=4)
 gold=(244,211,151); white=(255,255,255)
 if kind=="question":
  d.text((W//2,260),"ഇന്നത്തെ ബൈബിൾ ക്വിസ്",font=font(64),fill=gold,anchor="mm")
  f=font(58); yy=510
  for s in lines(d,q["question"],f,850):
   d.text((W//2,yy),s,font=f,fill=white,anchor="mm"); yy+=95
  yy+=50; f=font(45)
  for i,opt in enumerate(q["options"]):
   d.rounded_rectangle((95,yy-30,985,yy+70),radius=24,fill=(29,52,77),outline=(100,125,150),width=2)
   d.text((W//2,yy+20),["എ","ബി","സി","ഡി"][i]+". "+opt,font=f,fill=white,anchor="mm")
   yy+=130
 elif kind=="count":
  d.text((W//2,340),"ഉത്തരം കമന്റിൽ എഴുതൂ",font=font(56),fill=white,anchor="mm")
  d.text((W//2,900),str(num),font=font(300),fill=gold,anchor="mm")
 elif kind=="answer":
  d.text((W//2,380),"ശരിയായ ഉത്തരം",font=font(76),fill=gold,anchor="mm")
  ans=q["options"][q["answer_index"]]
  for i,s in enumerate(lines(d,ans,font(70),850)):
   d.text((W//2,800+i*110),s,font=font(70),fill=white,anchor="mm")
  d.text((W//2,1190),q["reference"],font=font(48),fill=gold,anchor="mm")
 else:
  d.text((W//2,700),"നിങ്ങളുടെ ഉത്തരം ശരിയായിരുന്നോ?",font=font(54),fill=white,anchor="mm")
  d.text((W//2,850),"കമന്റിൽ അറിയിക്കൂ",font=font(58),fill=gold,anchor="mm")
  d.text((W//2,1110),"സബ്സ്ക്രൈബ് ചെയ്യൂ",font=font(72),fill=white,anchor="mm")
  d.text((W//2,1240),"CHRISTIAN MELODY HUB",font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",34),fill=gold,anchor="mm")
 im.save(path)
class Voice:
 def __init__(self):
  from huggingface_hub import login
  from transformers import AutoModel
  raw=os.getenv("VOICE_REFERENCE_BASE64","")+os.getenv("VOICE_REFERENCE_BASE64_2","")
  b="".join(raw.split()); b+="="*((-len(b))%4)
  if not b: raise RuntimeError("VOICE_REFERENCE_BASE64 secret is missing")
  src=WORK/"voice_ref.bin"; src.write_bytes(base64.b64decode(b))
  self.ref=WORK/"voice_ref.wav"
  run(["ffmpeg","-y","-loglevel","error","-i",src,"-ac","1","-ar","24000","-af","dynaudnorm",self.ref])
  self.ref_text=os.getenv("VOICE_REFERENCE_TEXT","").strip()
  if not self.ref_text or not os.getenv("HF_TOKEN"): raise RuntimeError("VOICE_REFERENCE_TEXT or HF_TOKEN missing")
  login(token=os.environ["HF_TOKEN"])
  self.model=AutoModel.from_pretrained("ai4bharat/IndicF5",trust_remote_code=True,revision=REV)
  import inspect
  g=inspect.unwrap(type(self.model).forward).__globals__; original=g.get("infer_process")
  if not callable(original): raise RuntimeError("IndicF5 infer_process hook unavailable")
  def tuned(*a,**kw): kw["nfe_step"]=int(os.getenv("NFE_STEPS","16")); return original(*a,**kw)
  g["infer_process"]=tuned
  print("IndicF5 cloned voice ready",flush=True)
 def speak(self,text,out):
  import soundfile as sf
  a=self.model(text,ref_audio_path=str(self.ref),ref_text=self.ref_text)
  if getattr(a,"dtype",None)==np.int16: a=a.astype(np.float32)/32768
  sf.write(str(out),np.asarray(a,dtype=np.float32).flatten(),24000)
  # Slow the cloned narration slightly without lowering pitch; 0.88 = 12% slower.
  slowed=out.with_name(out.stem+"_slower.wav")
  run(["ffmpeg","-y","-loglevel","error","-i",out,"-filter:a","atempo=0.88",slowed])
  slowed.replace(out)
  duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(out)]))
  print(f"Applied natural speech pacing: 0.88x; duration={duration:.2f}s",flush=True)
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
 run(["ffmpeg","-y","-loglevel","error","-loop","1","-i",img,"-i",aud,"-t",str(dur),"-vf","scale=1080:1920,format=yuv420p","-r","30","-c:v","libx264","-preset","veryfast","-c:a","aac","-b:a","128k","-shortest",out])
def make_video(q,v):
 opts=q["options"]
 speech=[
  "നമസ്കാരം! ഇന്നത്തെ ബൈബിൾ ക്വിസിലേക്ക് സ്വാഗതം. "+q["question"]+" "+" ".join(["എ","ബി","സി","ഡി"][i]+". "+x+"." for i,x in enumerate(opts)),
  "നിങ്ങളുടെ ഉത്തരം മനസ്സിൽ തീരുമാനിക്കൂ. കമന്റിൽ എഴുതാൻ മറക്കരുതേ.",
  "ശരിയായ ഉത്തരം "+["എ","ബി","സി","ഡി"][q["answer_index"]]+": "+opts[q["answer_index"]]+". വേദഭാഗം: "+q["reference"]+".",
  "നിങ്ങളുടെ ഉത്തരം ശരിയായിരുന്നോ? കമന്റിൽ അറിയിക്കൂ. ഇഷ്ടപ്പെട്ടെങ്കിൽ സബ്സ്ക്രൈബ് ചെയ്യൂ. നാളെ വീണ്ടും കാണാം."
 ]
 aud=[]; dur=[]
 for i,s in enumerate(speech):
  p=WORK/f"voice{i}.wav"; dur.append(v.speak(s,p)); aud.append(p)
 imgs=[]
 for i,(kind,num) in enumerate([("question",None),("count",5),("count",4),("count",3),("count",2),("count",1),("answer",None),("outro",None)]):
  p=WORK/f"scene{i}.png"; card(p,kind,q,num); imgs.append(p)
 clips=[]
 for i in range(8):
  if 1<=i<=5:
   a=WORK/f"beep{i}.wav"; run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i",f"sine=frequency={650-i*30}:duration=1","-af","volume=0.07,afade=t=out:st=0.6:d=0.4",a]); length=1
  elif i==0: a=aud[0]; length=dur[0]
  elif i==6: a=aud[2]; length=dur[2]
  else: a=aud[3]; length=dur[3]
  if i==1:
   # The audience prompt is spoken over the first countdown card.
   pass
  p=WORK/f"part{i}.mp4"; clip(imgs[i],a,p,length); clips.append(p)
 # Include the spoken prompt before the five-second countdown.
 p=WORK/"prompt.png"; card(p,"count",q,5)
 promptclip=WORK/"prompt.mp4"; clip(p,aud[1],promptclip,dur[1])
 # Replace the first countdown slot with spoken prompt then count down.
 listing=[clips[0],promptclip]+clips[1:]
 txt=WORK/"concat.txt"; txt.write_text("".join("file '"+str(x.resolve())+"'\n" for x in listing))
 base=WORK/"base.mp4"; run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",txt,"-c","copy",base])
 total=sum(dur)+5; m=WORK/"peaceful_music.wav"; music(total,m); final=WORK/"quiz_short.mp4"
 run(["ffmpeg","-y","-loglevel","error","-i",base,"-i",m,"-filter_complex","[0:a]asplit=2[v][sc];[1:a]volume=0.42[m];[m][sc]sidechaincompress=threshold=0.025:ratio=8:attack=80:release=700[d];[v][d]amix=inputs=2:duration=first, loudnorm=I=-15:TP=-1.5:LRA=11[a]","-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","160k","-movflags","+faststart",final])
 return final
def main():
 bank=json.loads((ROOT/"quiz_bank.json").read_text(encoding="utf-8"))
 state=json.loads((ROOT/"quiz_state.json").read_text()) if (ROOT/"quiz_state.json").exists() else {"used_ids":[]}
 used=set(state.get("used_ids",[])); avail=[q for q in bank if q["id"] not in used]
 if not avail: used=set(); avail=bank
 q=random.choice(avail); print("Question:",q["id"],q["question"],flush=True)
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
if __name__=="__main__": main()
