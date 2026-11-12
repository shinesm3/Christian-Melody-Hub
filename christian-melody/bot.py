import os, json, subprocess, textwrap
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

W=Path("work"); W.mkdir(exist_ok=True)
NEEDED=["GEMINI_API_KEY","ELEVENLABS_API_KEY","YT_CLIENT_ID","YT_CLIENT_SECRET","YT_REFRESH_TOKEN","YT_CHANNEL_ID"]
missing=[x for x in NEEDED if not os.getenv(x)]
if missing: raise SystemExit("Missing Actions secrets/variable: "+", ".join(missing))

def song_data():
    prompt="""Write one original Malayalam Christian devotional worship song. Return JSON: title, description, lyrics (array of {section,lines}), music_prompt, tags. Malayalam script only; 4 lines per section; Verse 1, Chorus, Verse 2, Chorus, Bridge, Final Chorus. Theme: hope and comfort in Jesus. Original wording only; do not imitate existing songs or artists. music_prompt must describe an expressive sung lead vocal, piano, acoustic guitar, warm strings, gentle drums, memorable worship chorus, clear Malayalam diction. This must be singing, not spoken narration."""
    u="https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    r=requests.post(u,params={"key":os.environ["GEMINI_API_KEY"]},json={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseMimeType":"application/json","temperature":0.9}},timeout=120)
    r.raise_for_status()
    d=json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    if not d.get("lyrics") or not d.get("title"): raise RuntimeError("Incomplete lyrics response")
    return d

def audio(d):
    lyrics="\n".join(x.get("section","")+"\n"+"\n".join(x["lines"]) for x in d["lyrics"])
    prompt=d["music_prompt"]+"\nSing these exact original Malayalam lyrics naturally and clearly. Do not speak, translate, omit or replace lines.\n"+lyrics
    r=requests.post("https://api.elevenlabs.io/v1/music",headers={"xi-api-key":os.environ["ELEVENLABS_API_KEY"],"Content-Type":"application/json"},params={"output_format":"mp3_48000_192"},json={"prompt":prompt,"music_length_ms":210000,"model_id":"music_v2_5","force_instrumental":False},timeout=900)
    r.raise_for_status()
    p=W/"song.mp3"; p.write_bytes(r.content)
    if p.stat().st_size<100000: raise RuntimeError("Music response unexpectedly small")
    return p

def duration(p):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(p)]))

def font(sz):
    for f in ["/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf","/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf","/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if Path(f).exists():
            try: return ImageFont.truetype(f,sz,layout_engine=ImageFont.Layout.RAQM)
            except Exception: pass
    return ImageFont.load_default()

def frame(text,path,size=(1920,1080),is_title=False):
    w,h=size; im=Image.new("RGB",size); px=im.load()
    a=(9,19,48); b=(55,48,80); c=(190,116,75)
    for y in range(h):
        t=y/(h-1); x=t/.7 if t<.7 else (t-.7)/.3; p,q=(a,b) if t<.7 else (b,c)
        col=tuple(int(p[i]*(1-x)+q[i]*x) for i in range(3))
        for xx in range(w): px[xx,y]=col
    dr=ImageDraw.Draw(im); dr.polygon([(0,h),(0,h*.82),(w*.24,h*.7),(w*.5,h*.82),(w*.78,h*.69),(w,h*.82),(w,h)],fill=(14,18,43))
    f=font(74 if is_title else 58); lines=textwrap.wrap(text,32)
    lh=int(f.size*1.5); y=(h-lh*len(lines))//2
    for line in lines:
        bb=dr.textbbox((0,0),line,font=f); xx=(w-(bb[2]-bb[0]))//2
        dr.text((xx+3,y+3),line,font=f,fill=(0,0,0)); dr.text((xx,y),line,font=f,fill=(255,248,230)); y+=lh
    if is_title:
        small=font(32); brand="CHRISTIAN MELODY HUB"
        dr.text(((w-dr.textlength(brand,font=small))//2,h-95),brand,font=small,fill=(255,220,160))
    im.save(path,quality=94)

def render(d,mp3):
    dur=duration(mp3); lines=[l for s in d["lyrics"] for l in s.get("lines",[]) if l.strip()]
    if not lines: raise RuntimeError("No lyric lines")
    per=dur/len(lines); fd=W/"frames"; fd.mkdir(exist_ok=True); entries=[]
    for i,line in enumerate(lines):
        p=fd/f"{i:03}.jpg"; frame(line,p); entries += [f"file '{p.resolve()}'",f"duration {per:.3f}"]
    entries.append(f"file '{(fd/f'{len(lines)-1:03}.jpg').resolve()}'")
    listing=fd/"list.txt"; listing.write_text("\n".join(entries),encoding="utf-8")
    out=W/"christian-melody-hub-test.mp4"
    subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(listing),"-i",str(mp3),"-vf","fps=24,format=yuv420p","-c:v","libx264","-preset","veryfast","-c:a","aac","-b:a","192k","-shortest",str(out)],check=True)
    thumb=W/"thumbnail.jpg"; frame(d["title"],thumb,(1280,720),True)
    return out,thumb,dur

def main():
    d=song_data(); mp3=audio(d); video,thumb,dur=render(d,mp3)
    if dur<60: raise RuntimeError("Track shorter than 60 seconds")
    creds=Credentials(None,refresh_token=os.environ["YT_REFRESH_TOKEN"],token_uri="https://oauth2.googleapis.com/token",client_id=os.environ["YT_CLIENT_ID"],client_secret=os.environ["YT_CLIENT_SECRET"],scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt=build("youtube","v3",credentials=creds)
    ch=yt.channels().list(part="id,snippet",mine=True).execute().get("items",[])
    expected=os.environ["YT_CHANNEL_ID"]
    if not ch or ch[0]["id"]!=expected: raise RuntimeError("YouTube channel mismatch; upload cancelled.")
    lyrics="\n".join(l for s in d["lyrics"] for l in s["lines"])
    desc=d.get("description","")+"\n\n"+lyrics+"\n\nOriginal AI-assisted song.\n#MalayalamChristianSongs #ChristianWorship #ChristianMelodyHub"
    body={"snippet":{"title":(d["title"]+" | Malayalam Christian Worship | Christian Melody Hub")[:100],"description":desc,"tags":["Malayalam Christian songs","Christian worship","devotional songs","Christian Melody Hub"],"categoryId":"10"},"status":{"privacyStatus":"unlisted","selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
    v=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(video),mimetype="video/mp4",resumable=True,chunksize=8*1024*1024)).execute()
    yt.thumbnails().set(videoId=v["id"],media_body=MediaFileUpload(str(thumb),mimetype="image/jpeg")).execute()
    print("Uploaded Unlisted:", "https://youtu.be/"+v["id"])

if __name__=="__main__": main()
