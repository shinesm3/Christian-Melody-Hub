import os, re, json, time, base64, random, shutil, subprocess, urllib.parse, asyncio
from pathlib import Path
from io import BytesIO
import requests
from PIL import Image, ImageDraw, ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parent
WORK = Path("work_weekly_content")
WORK.mkdir(exist_ok=True)
STATE = Path(os.getenv("STATE_FILE", str(ROOT / "content_state.json")))
CHANNEL = "Christian Melody Hub"
W, H = 1080, 1920
KINDS = {
    "blessing": ("സുപ്രഭാതം", "Morning Blessing", "A warm morning blessing and encouragement for the day", 35, 45),
    "story": ("ബൈബിൾ കഥ", "Bible Story in 60 Seconds", "Retell one short Bible story faithfully and end with its lesson", 55, 70),
    "verse": ("ഇന്നത്തെ വചനം", "One Bible Verse", "One Bible verse reference, its meaning and one practical message for today", 40, 50),
    "prayer": ("ശുഭരാത്രി", "Night Prayer", "A calm night prayer for God's peace, rest and protection", 35, 45),
    "fact": ("അറിയാമോ?", "Bible Fact", "One well-established Bible fact with a supporting reference; do not speculate", 35, 45),
    "inspire": ("പ്രചോദനം", "Inspiration", "A short inspirational Christian reflection on faith and hope", 45, 60),
}
STORIES = [
    "David and Goliath (1 Samuel 17)", "Noah and the ark (Genesis 6–9)",
    "Joseph forgives his brothers (Genesis 45)", "Moses and the Red Sea (Exodus 14)",
    "Ruth stays with Naomi (Ruth 1)", "Daniel in the lions' den (Daniel 6)",
    "Esther's courage (Esther 4–8)", "Jesus calms the storm (Mark 4:35–41)",
    "Jesus feeds five thousand (John 6:1–14)", "The Good Samaritan (Luke 10:25–37)",
    "The lost sheep (Luke 15:1–7)", "The prodigal son (Luke 15:11–32)",
    "Zacchaeus meets Jesus (Luke 19:1–10)", "Lazarus is raised (John 11)",
]
REV = os.getenv("INDICF5_REV", "fb652a96e508091045890dae5bb99fe511facbcf")
NFE = int(os.getenv("NFE_STEPS", "16"))

def run(cmd):
    subprocess.run([str(x) for x in cmd], check=True)

def state_load():
    if STATE.exists():
        try: data = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception: data = {}
    else: data = {}
    data.setdefault("titles", [])
    data.setdefault("keys", [])
    data.setdefault("story_index", 0)
    return data

def llm(prompt):
    key = os.getenv("GEMINI_API_KEY", "")
    models = [x.strip() for x in os.getenv("GEMINI_MODELS", "gemini-2.5-flash,gemini-2.0-flash").split(",") if x.strip()]
    for model in models:
        if not key: break
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": key},
                json={"contents":[{"parts":[{"text":prompt}]}],
                      "generationConfig":{"responseMimeType":"application/json","temperature":0.75}},
                timeout=100)
            if r.ok:
                obj = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                return obj[0] if isinstance(obj, list) else obj
            print("Gemini", model, r.status_code, r.text[:300], flush=True)
        except Exception as e: print("Gemini error:", e, flush=True)
    groq = os.getenv("GROQ_API_KEY", "")
    if groq:
        r = requests.post("https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization":"Bearer "+groq},
            json={"model":os.getenv("GROQ_MODEL","llama-3.3-70b-versatile"),
                  "messages":[{"role":"user","content":prompt}],
                  "response_format":{"type":"json_object"}}, timeout=100)
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])
    raise RuntimeError("Text generation failed: configure GEMINI_API_KEY or GROQ_API_KEY")

def choose_kind():
    kind = os.getenv("KIND", "blessing").strip().lower()
    if kind not in KINDS: raise ValueError("KIND must be one of: "+", ".join(KINDS))
    return kind

def create_text(kind, st):
    label, en, task, low, high = KINDS[kind]
    story = ""
    if kind == "story":
        story = STORIES[st["story_index"] % len(STORIES)]
        task += ": " + story
    for attempt in range(4):
        c = llm(f"""Create a YouTube Short script for {CHANNEL}, a Malayalam Christian channel.
Series: {en}. Task: {task}.
Write natural spoken Malayalam in Malayalam script, around {low}-{high} words.
The first sentence must be a compelling hook for the first 3 seconds. Keep it biblically faithful, gentle and accessible.
Do not promise healing, wealth or guaranteed outcomes. Do not copy a published Bible translation or hymn; use your own wording.
For verse/fact, provide a precise Bible reference and do not invent facts. For story, stay within the cited story.
Avoid these recent titles: {st['titles'][-30:]}
Return JSON only: {{ "title_en":"short English title", "narration":"Malayalam narration", "reference":"Bible reference or empty", "image":"English cinematic vertical image prompt, no words or watermark", "hashtags":["tag1","tag2","tag3"] }}""")
        narration = str(c.get("narration","")).strip()
        title = str(c.get("title_en","")).strip()
        reference = str(c.get("reference","")).strip()
        if not title or len(narration.split()) < 18 or not re.search(r"[\u0d00-\u0d7f]", narration):
            print("Generated script failed validation; retrying.", flush=True); continue
        if kind in ("verse","fact") and not reference:
            print("Reference missing; retrying.", flush=True); continue
        key = re.sub(r"[^a-z0-9]", "", reference.lower()) if reference else re.sub(r"[^\u0d00-\u0d7f]", "", narration[:100])
        if key in st["keys"] or title.lower() in [x.lower() for x in st["titles"]]:
            print("Duplicate detected; retrying.", flush=True); continue
        c.update({"narration":narration,"title_en":title,"reference":reference,"key":key})
        return c
    raise RuntimeError("Could not generate a valid non-duplicate Malayalam script.")

def make_image(prompt, out):
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(
        "cinematic painterly biblical illustration, warm golden light, respectful, peaceful, vertical 9:16, no text, no watermark, "+prompt)
    headers = {}
    if os.getenv("POLLINATIONS_API_KEY"): headers["Authorization"] = "Bearer "+os.environ["POLLINATIONS_API_KEY"]
    try:
        r = requests.get(url, params={"width":W,"height":H,"model":"flux","nologo":"true"}, headers=headers, timeout=180)
        r.raise_for_status()
        if not r.headers.get("content-type","").startswith("image/"): raise RuntimeError("Image API did not return an image")
        im = Image.open(BytesIO(r.content)).convert("RGB")
        scale = max(W/im.width,H/im.height)
        im = im.resize((int(im.width*scale),int(im.height*scale)))
        x=(im.width-W)//2; y=(im.height-H)//2
        im.crop((x,y,x+W,y+H)).save(out)
    except Exception as e:
        print("Image generation failed; using a clean gradient background:", e, flush=True)
        im=Image.new("RGB",(W,H)); d=ImageDraw.Draw(im)
        for y in range(H):
            t=y/H; d.line((0,y,W,y),fill=(int(20+70*t),int(25+65*t),int(55+90*t)))
        im.save(out)
    return out

def font(size):
    choices = ["/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
               "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf"]
    for p in choices:
        if Path(p).exists():
            try: return ImageFont.truetype(p,size,layout_engine=ImageFont.Layout.RAQM)
            except Exception: pass
    try:
        p=subprocess.check_output(["fc-match","-f","%{file}","Noto Sans Malayalam"],text=True).strip()
        return ImageFont.truetype(p,size,layout_engine=ImageFont.Layout.RAQM)
    except Exception: return ImageFont.load_default()

def caption(text, out):
    im=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
    for y in range(1170,H):
        d.line((0,y,W,y),fill=(0,0,0,int(190*(y-1170)/(H-1170))))
    f=font(58); words=text.split(); lines=[]; line=""
    for word in words:
        test=(line+" "+word).strip()
        if d.textbbox((0,0),test,font=f)[2] <= 950 or not line: line=test
        else: lines.append(line); line=word
    if line: lines.append(line)
    y=1350-42*(len(lines)-1)
    for line in lines:
        box=d.textbbox((0,0),line,font=f); x=(W-(box[2]-box[0]))//2
        d.text((x,y),line,font=f,fill="white",stroke_width=4,stroke_fill="black")
        y+=92
    im.save(out)

def intro_label(text,out):
    im=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(im); f=font(54)
    box=d.textbbox((0,0),text,font=f); tw=box[2]-box[0]
    d.rounded_rectangle(((W-tw)//2-35,130,(W+tw)//2+35,235),radius=40,fill=(0,0,0,150))
    d.text(((W-tw)//2,145),text,font=f,fill=(255,225,160),stroke_width=2,stroke_fill="black")
    im.save(out)

def outro(out):
    im=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
    d.rectangle((0,1250,W,H),fill=(0,0,0,145))
    f=font(66); text="സബ്സ്ക്രൈബ് ചെയ്യൂ"; box=d.textbbox((0,0),text,font=f)
    d.text(((W-(box[2]-box[0]))//2,1400),text,font=f,fill="white",stroke_width=4,stroke_fill="black")
    f2=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",38)
    d.text((W//2-210,1510),CHANNEL,font=f2,fill=(255,225,160))
    im.save(out)

async def edge_tts(text,out):
    import edge_tts
    await edge_tts.Communicate(text,os.getenv("VOICE_ML","ml-IN-SobhanaNeural"),rate="-10%").save(str(out))

class Voice:
    def __init__(self):
        self.model=None
        if os.getenv("VOICE_ENGINE","indicf5") != "indicf5":
            raise RuntimeError("This workflow is configured for IndicF5 cloned voice only.")
        from huggingface_hub import login
        from transformers import AutoModel
        raw=os.getenv("VOICE_REFERENCE_BASE64","")+os.getenv("VOICE_REFERENCE_BASE64_2","")
        b64="".join(raw.split()); b64 += "="*((-len(b64))%4)
        if not b64: raise RuntimeError("VOICE_REFERENCE_BASE64 secret is missing")
        src=WORK/"voice_reference.bin"; src.write_bytes(base64.b64decode(b64))
        self.ref=WORK/"voice_reference.wav"
        run(["ffmpeg","-y","-loglevel","error","-i",src,"-ac","1","-ar","24000","-af","dynaudnorm",self.ref])
        self.ref_text=os.getenv("VOICE_REFERENCE_TEXT","").strip()
        if not self.ref_text: raise RuntimeError("VOICE_REFERENCE_TEXT variable is missing")
        login(token=os.environ["HF_TOKEN"])
        self.model=AutoModel.from_pretrained("ai4bharat/IndicF5",trust_remote_code=True,revision=REV)
        import inspect
        g=inspect.unwrap(type(self.model).forward).__globals__
        original=g.get("infer_process")
        if not callable(original): raise RuntimeError("IndicF5 infer_process hook unavailable; stopping safely.")
        if NFE < 1: raise ValueError("NFE_STEPS must be positive")
        def tuned(*args,**kwargs):
            kwargs["nfe_step"]=NFE
            return original(*args,**kwargs)
        g["infer_process"]=tuned
        print("IndicF5 ready; inference steps:",NFE,flush=True)
    def speak(self,text,out):
        import numpy as np, soundfile as sf
        audio=self.model(text,ref_audio_path=str(self.ref),ref_text=self.ref_text)
        if getattr(audio,"dtype",None)==np.int16: audio=audio.astype(np.float32)/32768.0
        sf.write(str(out),np.asarray(audio,dtype=np.float32).flatten(),24000)
        d=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(out)]))
        if not 3 < d < 100: raise RuntimeError(f"Unexpected cloned voice duration: {d}")
        return d

def make_video(c,kind,image,out):
    voice=Voice()
    wav=WORK/"narration.wav"; voice_duration=voice.speak(c["narration"],wav)
    label=WORK/"label.png"; intro_label(KINDS[kind][0],label)
    end=WORK/"outro.png"; outro(end)
    words=c["narration"].split()
    chunks=[" ".join(words[i:i+5]) for i in range(0,len(words),5)]
    total_chars=sum(len(x) for x in chunks); t=0.7; overlays=[]
    for i,ch in enumerate(chunks):
        a=t; t += max(0.1,voice_duration*len(ch)/total_chars)
        b=min(t+0.15,voice_duration+0.7)
        p=WORK/f"caption_{i}.png"; caption(ch,p); overlays.append((p,a,b))
    music_files=list((ROOT/"assets"/"music").glob("*.mp3"))
    music=WORK/"music.mp3"
    if music_files:
        run(["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i",random.choice(music_files),"-t",str(voice_duration+3),"-af","volume=0.16,afade=t=in:d=2",music])
    else:
        run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","anoisesrc=color=pink:amplitude=0.015","-t",str(voice_duration+3),"-af","lowpass=f=500,afade=t=in:d=2",music])
    total=voice_duration+3; frames=int(total*30)
    cmd=["ffmpeg","-y","-loglevel","error","-loop","1","-i",str(image),"-i",str(music),"-i",str(wav),"-i",str(label)]
    for p,_,_ in overlays: cmd += ["-i",str(p)]
    cmd += ["-i",str(end)]
    fc=f"[0:v]scale=2160:3840,zoompan=z='min(zoom+0.0005,1.12)':d={frames}:s={W}x{H}:fps=30,setsar=1[v0];[v0][3:v]overlay[v1]"
    cur=1
    for i,(_,a,b) in enumerate(overlays):
        fc += f";[v{cur}][{4+i}:v]overlay=enable='between(t,{a:.2f},{b:.2f})'[v{cur+1}]"; cur+=1
    fc += f";[v{cur}][{4+len(overlays)}:v]overlay=enable='between(t,{total-2.5:.2f},{total:.2f})'[vout]"
    fc += ";[2:a]adelay=700|700[voice];[1:a]volume=0.18[music];[voice][music]amix=inputs=2:duration=longest:normalize=0[aout]"
    cmd += ["-filter_complex",fc,"-map","[vout]","-map","[aout]","-t",str(total),"-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-r","30","-c:a","aac","-b:a","160k",str(out)]
    run(cmd)

def youtube():
    creds=Credentials(None,refresh_token=os.environ["CMH_YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"])
    yt=build("youtube","v3",credentials=creds)
    expected=os.environ["CMH_YOUTUBE_CHANNEL_ID"].strip()
    mine=yt.channels().list(part="id,snippet",mine=True).execute().get("items",[])
    if expected not in [x["id"] for x in mine]:
        raise RuntimeError("YouTube token does not belong to the configured Christian Melody Hub channel.")
    return yt

def upload_unlisted(yt,c,kind,video):
    privacy = os.getenv("UPLOAD_PRIVACY", "unlisted").strip().lower()
    if privacy not in ("unlisted", "public"):
        raise ValueError("UPLOAD_PRIVACY must be unlisted or public")
    label,en,*_=KINDS[kind]
    tags=[re.sub(r"[^\w]", "",x) for x in c.get("hashtags",[])[:8]]
    tags += ["Malayalam Christian","Bible","Christian Shorts","Christian Melody Hub"]
    reference=("\n\nBible reference: "+c["reference"]) if c.get("reference") else ""
    desc=(f"{en}{reference}\n\n{c['narration']}\n\nOriginal Malayalam devotional content. Narration and artwork are AI-assisted.\n\n#Shorts #MalayalamChristian #ChristianMelodyHub")
    body={"snippet":{"title":f"{c['title_en']} | {en} #Shorts"[:100],"description":desc[:4900],"tags":tags[:15],"categoryId":"22"},
          "status":{"privacyStatus":privacy,"selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
    result=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(video),resumable=True,chunksize=-1)).execute()
    print(f"{privacy.upper()} UPLOAD:",f"https://youtu.be/{result['id']}",flush=True)

def main():
    kind=choose_kind(); st=state_load()
    if kind=="story": st["story_index"] = st["story_index"] % len(STORIES)
    print("Generating content type:",kind,flush=True)
    content=create_text(kind,st)
    image=make_image(content.get("image","peaceful sunrise over a green valley"),WORK/"background.jpg")
    video=WORK/"weekly_short.mp4"
    make_video(content,kind,image,video)
    yt=youtube()
    upload_unlisted(yt,content,kind,video)
    # Save state only after a successful upload, with a unique run marker.
    st["titles"]=(st["titles"]+[content["title_en"]])[-300:]
    st["keys"]=(st["keys"]+[content["key"]])[-1000:]
    if kind=="story": st["story_index"] += 1
    tmp=STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(STATE)
    print("Content progress saved.",flush=True)

if __name__=="__main__":
    main()
