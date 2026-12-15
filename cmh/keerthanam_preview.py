"""Manual Unlisted Malayalam Keerthanam recitation preview using the existing IndicF5 clone."""
import os, re, json, subprocess
from pathlib import Path
from PIL import Image, ImageDraw
import bot

WORK = Path("work_keerthanam_preview")
WORK.mkdir(exist_ok=True)
W, H = 1080, 1920

def main():
    title = os.getenv("HYMN_TITLE", "").strip()
    lyrics = [x.strip() for x in os.getenv("HYMN_LYRICS", "").splitlines() if x.strip()]
    if not title:
        raise RuntimeError("Enter the Malayalam Keerthanam title in the workflow input.")
    if not 2 <= len(lyrics) <= 3:
        raise RuntimeError("Enter exactly 2 or 3 lyric lines.")
    if not re.search(r"[\u0d00-\u0d7f]", title + " " + " ".join(lyrics)):
        raise RuntimeError("Title and lyrics must be Malayalam text.")
    if os.getenv("VOICE_ENGINE", "").lower() != "indicf5" or os.getenv("REQUIRE_CLONE") != "1":
        raise RuntimeError("This preview is clone-only; no alternate voice is permitted.")

    narration = " ".join(lyrics)
    voice = WORK / "cloned_recitation.wav"
    bot.make_indicf5_voice(narration, voice)
    seconds = bot.media_duration(voice) + 1.5

    # Vertical devotional artwork with clear Malayalam lyric overlays.
    img = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(img)
    top, bottom = (18, 24, 58), (112, 73, 50)
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(top[i] * (1-t) + bottom[i] * t) for i in range(3))
        draw.line((0, y, W, y), fill=c)
    # Simple warm cross motif; no external copyrighted artwork.
    draw.rounded_rectangle((W//2-18, 360, W//2+18, 850), radius=12, fill=(236, 207, 150))
    draw.rounded_rectangle((W//2-150, 500, W//2+150, 540), radius=12, fill=(236, 207, 150))
    try:
        font = bot.font("Malayalam", 54)
        small = bot.font("Malayalam", 34)
    except Exception:
        font = bot.font("Malayalam", 48); small = font
    y = 1080
    for line in lyrics:
        box = draw.textbbox((0,0), line, font=font)
        x = (W - (box[2]-box[0]))//2
        draw.text((x+2,y+2), line, font=font, fill=(0,0,0))
        draw.text((x,y), line, font=font, fill=(255,248,230))
        y += 115
    label = "CHRISTIAN MELODY HUB"
    f2 = bot.font("English", 30)
    draw.text((W//2-draw.textlength(label,font=f2)//2, 1740), label, font=f2, fill=(236,207,150))
    still = WORK / "background.png"
    img.save(still)

    music = WORK / "soft_instrumental_bed.wav"
    subprocess.run([
        "ffmpeg","-y","-loglevel","error",
        "-f","lavfi","-i",f"aevalsrc=0.025*sin(2*PI*130.81*t)+0.018*sin(2*PI*164.81*t)+0.014*sin(2*PI*196*t)+0.010*sin(2*PI*261.63*t):s=44100:d="+f"{seconds:.2f}",
        "-af",f"lowpass=f=900,afade=t=in:d=2,afade=t=out:st={max(0,seconds-2):.2f}:d=2",
        "-c:a","pcm_s16le",str(music)
    ], check=True)
    video = WORK / "keerthanam_preview.mp4"
    subprocess.run([
        "ffmpeg","-y","-loglevel","error","-loop","1","-i",str(still),
        "-i",str(voice),"-i",str(music),
        "-filter_complex","[2:a]volume=0.18[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]",
        "-map","0:v","-map","[a]","-t",f"{seconds:.2f}",
        "-vf","scale=1080:1920,format=yuv420p","-r","25",
        "-c:v","libx264","-preset","veryfast","-c:a","aac","-b:a","192k","-shortest",str(video)
    ], check=True)

    bot.MODE = "test"  # test mode is always Unlisted
    description = title + "\n\n" + "\n".join(lyrics) + "\n\n"
    description += "ഈ വീഡിയോയിൽ വരികൾ നിലവിലുള്ള IndicF5 ക്ലോൺ ശബ്ദത്തിൽ സംസാരരൂപത്തിൽ അവതരിപ്പിച്ചിരിക്കുന്നു; ഇത് സ്വാഭാവികമായി പാടുന്ന ശബ്ദമല്ല.\n"
    description += "#ക്രിസ്തീയഗാനം #കീർത്തനം #ChristianMelodyHub #Shorts"
    video_id = bot.upload_video(
        video, f"{title} | Christian Melody Hub #Shorts",
        description, ["മലയാളം ക്രിസ്തീയ കീർത്തനം","ക്രിസ്തീയ ഗാനം","Christian Melody Hub"],
        category="10"
    )
    report = {"title":title,"lyrics":lyrics,"voice":"existing IndicF5 clone","presentation":"spoken recitation with soft instrumental bed","privacy":"unlisted","youtube_video_id":video_id,"youtube_url":f"https://youtu.be/{video_id}"}
    (WORK/"review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("UNLISTED PREVIEW UPLOADED:", report["youtube_url"], flush=True)

if __name__ == "__main__":
    main()
