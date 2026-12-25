"""Bible cartoon reels: HD 3D-cartoon style scenes with motion, Malayalam cloned-voice narration.

  python -u cmh/bible_cartoon.py                 # render only (video kept as a GitHub artifact)
  python -u cmh/bible_cartoon.py --upload public # render and upload

Each story is a list of scenes: an image prompt (English, for the picture) and the Malayalam narration.
Pictures come from Pollinations (FLUX), each scene gets its own slow camera move, scenes cross-fade,
the cloned voice reads every line and Malayalam captions follow the voice.
"""
import argparse, json, os, random, subprocess, sys, time, urllib.parse
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import weekly_content as wc  # Voice, caption(), outro(), youtube(): same voice and look as Morning Blessing

W, H, FPS = 1080, 1920, 30
WORK = Path("work_bible_cartoon"); WORK.mkdir(exist_ok=True)
STATE = HERE / "bible_cartoon_state.json"
STYLE = ("cute children's 3D cartoon movie still, kids animation film style, adorable round friendly characters with "
         "big sparkling eyes and gentle smiles, bright cheerful colors, soft warm lighting, clean simple background, "
         "highly detailed, ultra HD, vertical 9:16 composition, child-friendly biblical story, no text, no watermark, ")

STORIES = [
    {
        "id": "nativity",
        "title": "ഉണ്ണിയേശു ജനിച്ച കഥ | കുട്ടി ബൈബിൾ കഥകൾ | Kids Bible Story #Shorts",
        "label": "കുട്ടി ബൈബിൾ കഥകൾ",
        "reference": "ലൂക്കോസ് 1–2, മത്തായി 2",
        "scenes": [
            ("cute young Mary smiling in a small cozy house in Nazareth, a friendly glowing angel with soft white wings waving hello",
             "കൂട്ടുകാരേ, ഒരു ദിവസം നസറെത്തിൽ മറിയത്തിന്റെ അടുത്ത് ഒരു മാലാഖ വന്നു. നിനക്ക് ഒരു കുഞ്ഞുവാവ ജനിക്കും, അവന്റെ പേര് യേശു, എന്ന് മാലാഖ പറഞ്ഞു."),
            ("cute Joseph walking with a fluffy little donkey carrying Mary along a road toward a small town at sunset",
             "ജോസഫും മറിയവും ഒരു കുഞ്ഞിക്കഴുതയുമായി ബേത്‌ലഹേമിലേക്ക് ദൂരെ യാത്ര പോയി."),
            ("cute Joseph knocking at a busy little inn at night, a kind innkeeper pointing to a cozy stable, lanterns glowing",
             "അവിടെ എല്ലാ വീടുകളും നിറഞ്ഞിരുന്നു. അവർക്ക് ഒരു കാലിത്തൊഴുത്തിൽ ഇടം കിട്ടി."),
            ("cozy stable at night, cute Mary holding tiny baby Jesus wrapped in a soft cloth beside a wooden manger, smiling Joseph, cute sheep, cow and donkey watching, warm golden light",
             "ആ രാത്രി കുഞ്ഞുയേശു ജനിച്ചു. മറിയം വാവയെ തുണിയിൽ പൊതിഞ്ഞ് പുൽത്തൊട്ടിയിൽ കിടത്തി."),
            ("cute shepherd boys with fluffy sheep on a green hill at night, looking up surprised and happy at a friendly glowing angel in the starry sky",
             "വയലിൽ ആടുകളെ നോക്കിയിരുന്ന ഇടയന്മാർക്ക് മാലാഖ വന്ന് സന്തോഷവാർത്ത പറഞ്ഞു. പേടിക്കേണ്ട, രക്ഷകൻ ജനിച്ചിരിക്കുന്നു!"),
            ("many cute little angels singing happily in the night sky above a small town, golden sparkles and stars",
             "അപ്പോൾ ആകാശം നിറയെ മാലാഖമാർ വന്ന് പാട്ടുപാടി. ദൈവത്തിന് മഹത്വം, ഭൂമിയിൽ സമാധാനം!"),
            ("three cute wise men in colorful robes riding friendly camels, following a big bright star across the desert at night",
             "ദൂരെ നിന്ന് ജ്ഞാനികൾ ഒരു വലിയ നക്ഷത്രത്തെ നോക്കി യാത്ര ചെയ്ത് യേശുവിനെ കാണാൻ വന്നു."),
            ("three cute wise men kneeling and giving shiny gifts of gold, frankincense and myrrh to little Jesus on Mary's lap, everyone smiling, warm light",
             "അവർ യേശുവിന് പൊന്നും കുന്തുരുക്കവും മീറയും സമ്മാനമായി കൊടുത്തു. കൂട്ടുകാരേ, യേശു നമ്മളെ എല്ലാവരെയും സ്നേഹിക്കുന്നു. ആമേൻ എന്ന് കമന്റ് ചെയ്യൂ."),
        ],
    },
]


def run(cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(path)]))


def fetch_picture(prompt, out):
    """Same free settings as the working Bible Mystery images: model flux, no paid 'enhance', <=1024 px."""
    key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(STYLE + prompt)
    for attempt in range(1, 7):
        headers = {"Authorization": "Bearer " + key} if key and attempt % 2 == 1 else {}
        try:
            r = requests.get(url, params={"width": 576, "height": 1024, "seed": random.randint(1, 10**7),
                                          "nologo": "true", "model": "flux"}, headers=headers, timeout=240)
            ok_type = r.headers.get("content-type", "").startswith("image")
            if r.status_code == 200 and ok_type:
                im = Image.open(BytesIO(r.content)).convert("RGB")
                if im.width >= 400:
                    s = max(W / im.width, H / im.height)
                    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
                    l, t = (im.width - W) // 2, (im.height - H) // 2
                    im.crop((l, t, l + W, t + H)).save(out, quality=95)
                    return out
                print(f"Picture attempt {attempt}: image too small ({im.width}x{im.height})", flush=True)
            else:
                print(f"Picture attempt {attempt}: HTTP {r.status_code} {r.headers.get('content-type','')}", flush=True)
        except Exception as exc:
            print(f"Picture attempt {attempt} failed: {exc}", flush=True)
        time.sleep(8 * attempt)
    raise RuntimeError("Could not generate the scene picture: " + prompt[:60])


def scene_clip(img, seconds, index, out):
    """Slow camera move over a 2x-scaled picture: alternate push-in, pull-out and pans."""
    frames = int(seconds * FPS)
    moves = [
        ("1.0+0.12*on/{f}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        ("1.12-0.10*on/{f}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        ("1.10", "(iw-iw/zoom)*on/{f}", "ih/2-(ih/zoom/2)"),
        ("1.10", "(iw-iw/zoom)*(1-on/{f})", "ih/2-(ih/zoom/2)"),
    ]
    z, x, y = (m.format(f=frames) for m in moves[index % len(moves)])
    vf = (f"scale={W*2}:{H*2},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
          f"eq=saturation=1.08:contrast=1.03,setsar=1")
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", img, "-vf", vf, "-frames:v", frames,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out])


def build(story):
    voice = wc.Voice()
    clips, durs, captions, t = [], [], [], 0.0
    XF = 0.6
    for i, (prompt, line) in enumerate(story["scenes"]):
        print(f"Scene {i+1}/{len(story['scenes'])}", flush=True)
        img = WORK / f"scene_{i}.jpg"; fetch_picture(prompt, img)
        wav = WORK / f"voice_{i}.wav"; d = voice.speak(line, wav)
        seconds = d + 1.0
        clip = WORK / f"clip_{i}.mp4"; scene_clip(img, seconds, i, clip)
        cap = WORK / f"cap_{i}.png"; wc.caption(line, cap)
        start = t + 0.4
        captions.append((cap, start, start + d))
        clips.append(clip); durs.append(seconds)
        t += seconds - XF
    total = t + XF
    # cross-fade scenes together
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for c in clips: cmd += ["-i", c]
    fc, prev, off = "", "0:v", 0.0
    for i in range(1, len(clips)):
        off += durs[i - 1] - XF
        fc += f"[{prev}][{i}:v]xfade=transition=fade:duration={XF}:offset={off:.2f}[x{i}];"
        prev = f"x{i}"
    silent = WORK / "scenes.mp4"
    cmd += ["-filter_complex", fc.rstrip(";"), "-map", f"[{prev}]", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-pix_fmt", "yuv420p", silent]
    run(cmd)
    # narration track: each line placed at its scene start
    narr = WORK / "narration.wav"
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for i in range(len(clips)): cmd += ["-i", WORK / f"voice_{i}.wav"]
    mix = "".join(f"[{i}:a]adelay={int(captions[i][1]*1000)}|{int(captions[i][1]*1000)}[a{i}];" for i in range(len(clips)))
    mix += "".join(f"[a{i}]" for i in range(len(clips))) + f"amix=inputs={len(clips)}:normalize=0[out]"
    run(cmd + ["-filter_complex", mix, "-map", "[out]", "-t", f"{total:.2f}", narr])
    # music bed (repo music if present, else soft pad)
    music_files = list((HERE / "assets" / "music").glob("*.mp3"))
    music = WORK / "music.wav"
    if music_files:
        run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", random.choice(music_files),
             "-t", f"{total:.2f}", "-af", "volume=0.14,afade=t=in:d=2", music])
    else:
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.012",
             "-t", f"{total:.2f}", "-af", "lowpass=f=500,afade=t=in:d=2", music])
    # captions, label, outro and final mix
    label = WORK / "label.png"; wc.intro_label(story["label"], label)
    end = WORK / "outro.png"; wc.outro(end)
    out = WORK / "bible_cartoon.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", narr, "-i", music, "-i", label]
    for c, _, _ in captions: cmd += ["-i", c]
    cmd += ["-i", end]
    fc = "[0:v][3:v]overlay=enable='lt(t,4)'[v0]"
    for i, (_, a, b) in enumerate(captions):
        fc += f";[v{i}][{4+i}:v]overlay=enable='between(t,{a:.2f},{b:.2f})'[v{i+1}]"
    n = len(captions)
    fc += f";[v{n}][{4+n}:v]overlay=enable='gt(t,{total-2.2:.2f})'[vout]"
    fc += ";[1:a]volume=1.0[n];[2:a]volume=0.9[m];[n][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5[aout]"
    run(cmd + ["-filter_complex", fc, "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.2f}", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", out])
    print(f"VIDEO READY: {out} ({total:.1f}s)", flush=True)
    return out


def upload(story, video, privacy):
    yt = wc.youtube()
    desc = (f"{story['title']}\n\nബൈബിൾ ഭാഗം: {story['reference']}\n\n"
            "Original Malayalam Bible cartoon. Narration and artwork are AI-assisted.\n"
            "#Shorts #BibleStory #MalayalamChristian #ChristianMelodyHub")
    body = {"snippet": {"title": story["title"][:100], "description": desc, "categoryId": "22",
                        "tags": ["Kids Bible Story", "കുട്ടി ബൈബിൾ കഥകൾ", "Malayalam Bible Story", "Bible Cartoon", "Christian Melody Hub", "Shorts"]},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    from googleapiclient.http import MediaFileUpload
    for attempt in range(1, 4):
        try:
            res = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(
                str(video), mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024)).execute(num_retries=3)
            break
        except (BrokenPipeError, ConnectionError, OSError) as exc:
            print(f"Upload connection problem (attempt {attempt}/3): {exc}", flush=True)
            if attempt == 3: raise
            time.sleep(20 * attempt); yt = wc.youtube()
    print(f"UPLOADED {privacy.upper()}: https://youtu.be/{res['id']}", flush=True)
    return res["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upload", choices=["no", "unlisted", "public"], default="no")
    args = ap.parse_args()
    state = json.loads(STATE.read_text()) if STATE.exists() else {"done": []}
    story = next((s for s in STORIES if s["id"] not in state["done"]), None)
    if story is None:
        print("All Bible cartoon stories are already uploaded; add a new one to STORIES.")
        return
    video = build(story)
    if args.upload != "no":
        upload(story, video, args.upload)
        state["done"].append(story["id"])
        STATE.write_text(json.dumps(state, indent=2) + "\n")


if __name__ == "__main__":
    main()
