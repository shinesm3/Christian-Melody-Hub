import json, os, random, subprocess
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont
import bot

WORK=Path("work_bible_shock"); WORK.mkdir(exist_ok=True)
W,H=1080,1920
NARR=[
"ഒരു നിമിഷം ചിന്തിച്ചുനോക്കൂ... ഭൂമിയിൽ ആദവും ഹവ്വയും മാത്രമാണ് ആദ്യ മനുഷ്യരായിരുന്നതെങ്കിൽ, കായീൻ വിവാഹം ചെയ്തത് ആരെയാണ്?",
"ഉൽപത്തി പുസ്തകത്തിൽ കായീൻ തന്റെ ഭാര്യയോടൊപ്പം താമസിച്ചതായി പറയുന്നു. പക്ഷേ അവൾ ആരായിരുന്നു? അവളുടെ പേര് എന്തായിരുന്നു?",
"ഉൽപത്തി അഞ്ച് നാല് പറയുന്നു, ആദാമിന് മറ്റു പുത്രന്മാരും പുത്രിമാരും ഉണ്ടായിരുന്നു. അതിനാൽ കായീൻ ആദാമിന്റെയും ഹവ്വയുടെയും മറ്റൊരു സന്തതിയിൽപ്പെട്ട സ്ത്രീയെ വിവാഹം ചെയ്തിരിക്കാമെന്നാണ് സാധാരണ വ്യാഖ്യാനം. എന്നാൽ ബൈബിൾ അവളുടെ പേര് പറയുന്നില്ല.",
"ഇതാണ് ശ്രദ്ധിക്കേണ്ടത്: ചില ചോദ്യങ്ങൾക്ക് വചനത്തിൽ നേരിട്ടുള്ള ഉത്തരമുണ്ട്. ചിലതിന് വചനത്തിന്റെ പശ്ചാത്തലത്തിൽ നിന്നാണ് ഉത്തരം മനസ്സിലാക്കേണ്ടത്. ഇനിയും ഇത്തരം ചോദ്യങ്ങൾക്കായി Christian Melody Hub സബ്സ്ക്രൈബ് ചെയ്യൂ."
]
QUERIES=["eden garden sunrise nature","ancient desert village landscape","ancient middle east village walking","old bible parchment candle"]

def run(cmd): subprocess.run([str(x) for x in cmd],check=True)
def stock(query,out):
 key=os.getenv("PIXABAY_API_KEY","").strip()
 if not key: raise RuntimeError("Missing PIXABAY_API_KEY GitHub secret; real moving clips are required for this test.")
 r=requests.get("https://pixabay.com/api/videos/",params={"key":key,"q":query,"video_type":"film","safesearch":"true","per_page":25},timeout=45); r.raise_for_status()
 hits=r.json().get("hits",[]); random.shuffle(hits)
 for hit in hits:
  for size in ("large","medium","small","tiny"):
   v=hit.get("videos",{}).get(size)
   if v and v.get("url") and v.get("width",0)>=480 and v.get("height",0)>=480:
    data=requests.get(v["url"],timeout=120); data.raise_for_status()
    if len(data.content)>50000: Path(out).write_bytes(data.content); return Path(out)
 raise RuntimeError("No suitable moving video found for query: "+query)

def caption(text,out):
 im=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
 fp=subprocess.check_output(["fc-match","-f","%{file}","Noto Sans Malayalam:style=Bold"],text=True).strip()
 f=ImageFont.truetype(fp,44,layout_engine=ImageFont.Layout.RAQM)
 lines=[]; cur=""
 for word in text.split():
  candidate=(cur+" "+word).strip()
  if d.textbbox((0,0),candidate,font=f)[2]<930 or not cur: cur=candidate
  else: lines.append(cur); cur=word
 if cur: lines.append(cur)
 lines=lines[:4]; y=1360; lh=66
 d.rounded_rectangle((45,1320,1035,1320+len(lines)*lh+55),radius=24,fill=(0,0,0,155))
 for line in lines:
  bb=d.textbbox((0,0),line,font=f,stroke_width=2)
  d.text(((W-(bb[2]-bb[0]))/2,y),line,font=f,fill="white",stroke_width=2,stroke_fill="black"); y+=lh
 im.save(out)

def main():
 os.environ["VOICE_ENGINE"]="indicf5"; os.environ["REQUIRE_CLONE"]="1"
 bot.MODE="test"; bot.WORK=WORK
 bot.get_youtube()
 scenes=[]; audios=[]
 for i,text in enumerate(NARR):
  audio=WORK/f"voice_{i}.mp3"; bot.make_indicf5_voice(text,audio); audios.append(audio)
  clip=stock(QUERIES[i],WORK/f"stock_{i}.mp4")
  cap=WORK/f"caption_{i}.png"; caption(text,cap)
  dur=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(audio)],text=True).strip())+.35
  out=WORK/f"scene_{i}.mp4"
  fade=str(round(max(dur-.3,0),2))
  filt="[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=-0.06:saturation=1.05,setsar=1[bg];[bg]drawbox=x=0:y=1280:w=1080:h=640:color=black@0.16:t=fill[shade];[shade][1:v]overlay=0:0:format=auto,fade=t=in:st=0:d=0.25,fade=t=out:st="+fade+":d=0.3[v]"
  run(["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i",clip,"-i",cap,"-t",str(dur),"-filter_complex",filt,"-map","[v]","-an","-r","25","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",out])
  scenes.append(out); print(f"Scene {i+1}/4 complete with moving footage and cloned voice.",flush=True)
 vlist=WORK/"scenes.txt"; vlist.write_text("\n".join("file '"+str(p.resolve())+"'" for p in scenes))
 run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",vlist,"-c","copy",WORK/"picture.mp4"])
 alist=WORK/"audio.txt"; alist.write_text("\n".join("file '"+str(p.resolve())+"'" for p in audios))
 run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",alist,"-c:a","pcm_s16le",WORK/"narration.wav"])
 total=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(WORK/"narration.wav")],text=True).strip())
 music=WORK/"music.mp3"; bot.make_music(total,music)
 final=WORK/"bible_shock_test.mp4"
 run(["ffmpeg","-y","-loglevel","error","-i",WORK/"picture.mp4","-i",WORK/"narration.wav","-i",music,"-filter_complex","[2:a]volume=0.075[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]","-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",final])
 frame=WORK/"thumb_frame.jpg"; run(["ffmpeg","-y","-loglevel","error","-ss","1","-i",scenes[0],"-frames:v","1",frame])
 thumb=Image.open(frame).convert("RGB").resize((1280,720)); d=ImageDraw.Draw(thumb)
 d.rectangle((0,440,1280,720),fill=(0,0,0,150))
 fp=subprocess.check_output(["fc-match","-f","%{file}","Noto Sans Malayalam:style=Bold"],text=True).strip()
 f=ImageFont.truetype(fp,76,layout_engine=ImageFont.Layout.RAQM)
 d.text((640,530),"കായീന്റെ ഭാര്യ ആരാണ്?",font=f,anchor="mm",fill="white",stroke_width=3,stroke_fill="black")
 thumbnail=WORK/"thumbnail.jpg"; thumb.save(thumbnail,quality=92)
 ref="ഉൽപത്തി 4:16–17; ഉൽപത്തി 5:4"
 report={"series":"BIBLE SHOCK","title":"കായീന്റെ ഭാര്യ ആരായിരുന്നു?","reference":ref,"narration":NARR,"privacy":"unlisted","format":"vertical 9:16, real moving stock clips, IndicF5 Malayalam clone, subtitles and soft music"}
 (WORK/"episode_review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
 vid=bot.upload_video(final,"കായീന്റെ ഭാര്യ ആരായിരുന്നു? | BIBLE SHOCK #Shorts","\n".join(NARR)+"\n\n📖 ബൈബിൾ ഭാഗം: "+ref+"\n\nChristian Melody Hub സബ്സ്ക്രൈബ് ചെയ്യൂ.\n\n#BibleShock #MalayalamChristian #ChristianMelodyHub #Shorts",["BibleShock","MalayalamChristian","ChristianMelodyHub","BibleQuestions","Shorts"],category="27",thumbnail=thumbnail)
 report["youtube_video_id"]=vid; report["youtube_url"]="https://youtu.be/"+vid
 (WORK/"episode_review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
 print("UNLISTED TEST UPLOAD COMPLETE: "+report["youtube_url"],flush=True)
if __name__=="__main__": main()
