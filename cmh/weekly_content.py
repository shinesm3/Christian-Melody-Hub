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
    "christmas": ("ക്രിസ്മസ്", "Christmas Special", "A warm, joyful Christmas Short for Malayalam families", 40, 55),
}
CHRISTMAS_TOPICS = [
    "The journey of Mary and Joseph to Bethlehem (Luke 2:1-7); mention how Kerala homes prepare for Christmas",
    "The star that led the wise men (Matthew 2:1-10); connect it to the Christmas star (നക്ഷത്രം) hung in Kerala homes",
    "Jesus laid in a manger (Luke 2:7); connect it to the crib (പുൽക്കൂട്) Kerala families build",
    "The angels and the shepherds (Luke 2:8-20); connect it to carol singing (കരോൾ) going house to house in Kerala",
    "Immanuel, God with us (Matthew 1:23); a Christmas Eve blessing before midnight Mass (പാതിരാ കുർബാന)",
    "Christmas Day blessing for every family: joy, peace and love because Jesus is born (Luke 2:10-11)",
    "The gifts of the wise men (Matthew 2:11); what gift can we give Jesus this Christmas",
]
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
    import ai_text
    return ai_text.generate(prompt, temperature=0.8)

# A new verse every day for Night Prayer, so the AI does not keep choosing the same one.
VERSES = {
    "prayer": ["Psalm 4:8", "Psalm 121:3-4", "Matthew 11:28", "Psalm 23:1-4", "John 14:27", "Psalm 91:1-2", "Philippians 4:6-7",
               "Proverbs 3:24", "Isaiah 41:10", "Psalm 46:10", "1 Peter 5:7", "Psalm 63:6-8", "Lamentations 3:22-23", "Psalm 3:5",
               "Isaiah 26:3", "Psalm 62:1-2", "Exodus 33:14", "Psalm 139:11-12", "Romans 8:38-39", "Psalm 127:2", "Mark 4:39",
               "Psalm 16:8-9", "Numbers 6:24-26", "Psalm 34:4", "Isaiah 40:31", "Psalm 42:8", "2 Thessalonians 3:16",
               "Psalm 55:22", "Jeremiah 31:25", "Psalm 141:2", "Deuteronomy 31:8"],
}
DEVOTIONAL = ("blessing", "prayer", "christmas", "inspire")

def choose_kind():
    kind = os.getenv("KIND", "blessing").strip().lower()
    if kind not in KINDS: raise ValueError("KIND must be one of: "+", ".join(KINDS))
    return kind

PRAYER_FALLBACKS = [
    ("Rest in His Peace", "ഇന്ന് നിങ്ങൾ ക്ഷീണിച്ചിരിക്കുകയാണോ? കർത്താവേ, ഈ ദിവസത്തിന്റെ എല്ലാ ഭാരങ്ങളും ഞങ്ങൾ അങ്ങയുടെ കരങ്ങളിൽ സമർപ്പിക്കുന്നു. ഞങ്ങളുടെ മനസ്സിന് ശാന്തിയും ശരീരത്തിന് നല്ല വിശ്രമവും നൽകണമേ. ഈ രാത്രി ഞങ്ങളുടെ ഭവനത്തെ കാത്തുകൊള്ളണമേ. പുതിയ പ്രത്യാശയോടെ ഉണരാൻ കൃപ നൽകണമേ. ആമേൻ.", "quiet moonlit village with warm window lights"),
    ("Thank You for Today", "ഇന്നത്തെ ദിവസത്തിന് നന്ദി പറയാം. സ്നേഹമുള്ള ദൈവമേ, ഇന്ന് ഞങ്ങളെ നടത്തിയ അങ്ങയുടെ കരുതലിന് നന്ദി. ഞങ്ങൾക്ക് പറ്റിയ തെറ്റുകൾ ക്ഷമിക്കണമേ. മറ്റുള്ളവരോട് ക്ഷമിക്കാനുള്ള മനസ്സും നൽകണമേ. നന്ദി നിറഞ്ഞ ഹൃദയത്തോടെ ഈ രാത്രി ശാന്തമായി ഉറങ്ങാൻ ഞങ്ങളെ സഹായിക്കണമേ. ആമേൻ.", "starry sky over a calm lake"),
    ("Watch Over My Family", "നിങ്ങളുടെ കുടുംബത്തിനായി പ്രാർത്ഥിക്കാം. കർത്താവേ, ഞങ്ങളുടെ മാതാപിതാക്കളെയും മക്കളെയും പ്രിയപ്പെട്ടവരെയും അങ്ങയുടെ കരങ്ങളിൽ ഏൽപ്പിക്കുന്നു. ദൂരെയുള്ളവർക്കും രോഗികൾക്കും അങ്ങ് കൂട്ടായിരിക്കണമേ. ഞങ്ങളുടെ വീട്ടിൽ സ്നേഹവും ഐക്യവും നിറയ്ക്കണമേ. ഈ രാത്രി സമാധാനത്തിന്റെ രാത്രിയാകട്ടെ. ആമേൻ.", "warm glowing home under a peaceful night sky"),
    ("When Worry Keeps You Awake", "ആശങ്കകൾ ഉറക്കം കെടുത്തുന്നുവോ? ദൈവമേ, നാളെയെക്കുറിച്ചുള്ള ഭയങ്ങൾ ഞങ്ങൾ അങ്ങയോട് പറയുന്നു. ഞങ്ങൾക്ക് കാണാൻ കഴിയാത്ത വഴിയും അങ്ങ് അറിയുന്നുവല്ലോ. കലങ്ങിയ മനസ്സിനെ ശാന്തമാക്കണമേ. അങ്ങ് കൂടെയുണ്ടെന്ന ഉറപ്പിൽ കണ്ണുകൾ അടയ്ക്കാൻ ഞങ്ങളെ സഹായിക്കണമേ. ആമേൻ.", "soft moonlight through clouds over quiet hills"),
    ("A Quiet Heart", "ഒരു നിമിഷം ശാന്തമായിരിക്കാം. കർത്താവേ, തിരക്കുകൾ നിറഞ്ഞ ഈ ദിവസം അവസാനിക്കുമ്പോൾ ഞങ്ങൾ അങ്ങയുടെ സന്നിധിയിൽ വരുന്നു. ഞങ്ങളുടെ ചിന്തകളെ നിശ്ശബ്ദമാക്കണമേ. ഒറ്റയ്ക്കാണെന്ന് തോന്നുന്നവർക്ക് അങ്ങയുടെ സാന്നിധ്യം അനുഭവമാകട്ടെ. ഈ രാത്രി അങ്ങയുടെ സമാധാനത്തിൽ ഞങ്ങൾ വിശ്രമിക്കട്ടെ. ആമേൻ.", "single candle glowing beside an open window at night"),
    ("Strength for Tomorrow", "നാളെ എന്താകുമെന്ന് ഓർക്കുകയാണോ? സ്നേഹപിതാവേ, നാളത്തെ ദിവസവും അങ്ങയുടെ കരങ്ങളിലാണ്. ഞങ്ങൾക്ക് വേണ്ട ശക്തിയും ജ്ഞാനവും നൽകണമേ. ജോലിയിലും പഠനത്തിലും തീരുമാനങ്ങളിലും ഞങ്ങളെ നയിക്കണമേ. ഇന്ന് രാത്രി ഭയമില്ലാതെ വിശ്രമിക്കാൻ കൃപ നൽകണമേ. ആമേൻ.", "mountain valley under bright stars before dawn"),
    ("Comfort for the Hurting", "ഇന്ന് മനസ്സ് വേദനിക്കുന്നുണ്ടോ? കരുണയുള്ള ദൈവമേ, ആരോടും പറയാത്ത ഞങ്ങളുടെ സങ്കടങ്ങൾ അങ്ങ് അറിയുന്നു. കരയുന്നവർക്ക് ആശ്വാസമാകണമേ. തളർന്ന ഹൃദയങ്ങളെ താങ്ങണമേ. ഈ രാത്രി അങ്ങയുടെ സ്നേഹം ഞങ്ങളെ പൊതിയട്ടെ. പ്രത്യാശയോടെ നാളെ ഉണരാൻ സഹായിക്കണമേ. ആമേൻ.", "gentle golden light breaking through night clouds over the sea"),
]

def create_text(kind, st):
    label, en, task, low, high = KINDS[kind]
    if kind == "story":
        story = STORIES[st["story_index"] % len(STORIES)]
        task += ": " + story
    if kind == "christmas":
        task += ": " + CHRISTMAS_TOPICS[st["story_index"] % len(CHRISTMAS_TOPICS)]
        task += ". Keep Bible facts exact to the cited passage; Kerala traditions are mentioned only as customs, not as Bible facts. Start with a joyful hook. Title in English must include 'Christmas'"

    window = 45 if kind in DEVOTIONAL else 1000      # a devotional verse or title may return after 45 videos
    recent_titles = [str(x).lower() for x in st.get("titles", [])[-window:]]
    recent_keys = set(str(x) for x in st.get("keys", [])[-window:])
    verses = VERSES.get(kind)
    offset = len(st.get("keys", []))
    spare, feedback = None, ""

    import ai_text
    for attempt in range(8):
        verse_rule = (f"Base it on {verses[(offset + attempt) % len(verses)]} and give exactly that reference. "
                      "Write a fresh opening line that fits this verse; do not reuse the example questions above." if verses else "")
        try:
            c = llm(f"""Create a YouTube Short script for {CHANNEL}, a Malayalam Christian channel.
Series: {en}. Task: {task}.
Write natural spoken Malayalam in Malayalam script, around {low}-{high} words.
The first sentence must be a short, direct hook (max 6 words) that speaks to the viewer's heart, for example a gentle question like "നിങ്ങൾ തളർന്നിരിക്കുകയാണോ?" or "ഇന്ന് മനസ്സ് ഭാരപ്പെട്ടിരിക്കുന്നുവോ?". Never start with a greeting or the channel name. Keep it biblically faithful, gentle and accessible.
Do not promise healing, wealth or guaranteed outcomes. Do not copy a published Bible translation or hymn; use your own wording.
{verse_rule}{feedback}
For verse/fact, provide a precise Bible reference and do not invent facts. For story, stay within the cited story.
Avoid these recent titles: {st['titles'][-window:][-60:]}
Return JSON only: {{ "title_en":"short English title", "narration":"Malayalam narration", "reference":"Bible reference or empty", "image":"English cinematic vertical image prompt, no words or watermark", "hashtags":["tag1","tag2","tag3"] }}""")
        except Exception as exc:
            print(f"Text generation attempt {attempt + 1} failed: {exc}", flush=True)
            break          # ai_text already waited and retried with every model

        if not isinstance(c, dict):
            print("Generated response was not a JSON object; retrying.", flush=True)
            continue
        narration = str(c.get("narration", "")).strip()
        title = str(c.get("title_en", "")).strip()
        reference = str(c.get("reference", "")).strip()
        if not title or len(narration.split()) < 18 or not re.search(r"[\u0d00-\u0d7f]", narration):
            print("Generated script failed validation; retrying.", flush=True)
            continue
        if kind in ("verse", "fact") and not reference:
            print("Reference missing; retrying.", flush=True)
            continue
        key = ai_text.ref_key(reference) if reference else re.sub(r"[^\u0d00-\u0d7f]", "", narration[:100])
        duplicate = key in recent_keys or title.lower() in recent_titles
        if kind in ("blessing", "prayer", "christmas", "inspire", "verse") and "ആമേൻ" not in narration[-60:]:
            narration = narration.rstrip() + " ആമേൻ എന്ന് കമന്റ് ചെയ്യൂ."
        c.update({"narration": narration, "title_en": title, "reference": reference, "key": key})
        if duplicate:
            print(f"Repeated title or verse ({title} / {reference}); asking for a different one.", flush=True)
            feedback = f"\nDo NOT use the title '{title}' or the verse '{reference}' again. Choose a clearly different title."
            spare = spare or c
            continue
        print(f"AI script accepted on attempt {attempt + 1}.", flush=True)
        return c

    from datetime import datetime, timezone
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    if spare and kind in DEVOTIONAL:      # newly written text; only its title or verse was used before
        spare["title_en"] = f"{spare['title_en']} {day}"
        print("Using the newly written script with a dated title.", flush=True)
        return spare
    if kind == "prayer":
        fallback_title, narration, image = PRAYER_FALLBACKS[offset % len(PRAYER_FALLBACKS)]
        print("Every AI model failed; using a stored night prayer.", flush=True)
        return {"title_en": f"{fallback_title} {day}", "narration": narration + " ആമേൻ എന്ന് കമന്റ് ചെയ്യൂ.", "reference": "",
                "image": image, "hashtags": ["MalayalamChristian", "NightPrayer", "ChristianMelodyHub"],
                "key": f"fallback-prayer-{day}"}
    if kind != "blessing":
        raise RuntimeError(f"Could not generate a valid non-duplicate {kind} script.")

    # Reviewed Malayalam fallback scripts keep the daily blessing running if AI validation fails.
    fallbacks = [
        ("God's Care", "ഇന്ന് ഒരു പുതിയ ദിവസമാണ്. ഇന്നലെ നേരിട്ട ബുദ്ധിമുട്ടുകൾ എന്തായാലും, ദൈവത്തിന്റെ സ്നേഹം ഇന്നും നിന്നോടൊപ്പമുണ്ട്. ഭയത്തേക്കാൾ വിശ്വാസത്തിന് ഇടം കൊടുക്കൂ. ഓരോ ചെറിയ ചുവടിലും ദൈവത്തിന്റെ വഴികാട്ടൽ തേടൂ. നിന്റെ ചിന്തകളും ആശങ്കകളും പ്രാർത്ഥനയിൽ അവനോട് പറയൂ. ഇന്നത്തെ ദിവസം സമാധാനത്തോടെയും പ്രത്യാശയോടെയും ആരംഭിക്കട്ടെ. കർത്താവ് നിന്നെയും നിന്റെ കുടുംബത്തെയും അനുഗ്രഹിക്കട്ടെ.", "sunrise over a quiet green valley"),
        ("Hope for Today", "നിന്റെ മനസ്സിൽ ഇന്ന് പല ചിന്തകളുണ്ടാകാം. എങ്കിലും ഈ പ്രഭാതം ഒരു പുതിയ പ്രത്യാശയോടെ സ്വീകരിക്കൂ. ദൈവം നിന്റെ ജീവിതത്തെ അറിയുന്നു; നിന്റെ പ്രാർത്ഥനകളും അവന്റെ മുമ്പിൽ വിലപ്പെട്ടതാണ്. തിരക്കിനിടയിലും ഒരു നിമിഷം നിശ്ശബ്ദമായി പ്രാർത്ഥിക്കൂ. ശരിയായ തീരുമാനങ്ങൾ എടുക്കാൻ ജ്ഞാനവും മുന്നോട്ട് പോകാൻ ധൈര്യവും ലഭിക്കട്ടെ. നിന്റെ വീടും ജോലിയും യാത്രകളും ദൈവത്തിന്റെ സമാധാനത്തിൽ ആയിരിക്കട്ടെ.", "golden morning light entering a peaceful home"),
        ("Peaceful Morning", "ഇന്നത്തെ ദിവസം എങ്ങനെയായിരിക്കുമെന്ന് നിനക്കറിയില്ലായിരിക്കാം. പക്ഷേ ഓരോ നിമിഷവും ദൈവത്തിന്റെ സാന്നിധ്യം തേടാം. വിഷമങ്ങൾ മാത്രം ചിന്തിച്ച് നിന്റെ സന്തോഷം നഷ്ടപ്പെടുത്തരുത്. നന്ദിയോടെ ദിവസം തുടങ്ങൂ; ചെയ്യേണ്ട കാര്യങ്ങൾ വിശ്വാസത്തോടെ ചെയ്യൂ. ക്ഷമിക്കാനും സ്നേഹിക്കാനും മറ്റുള്ളവരെ സഹായിക്കാനും നിനക്ക് ശക്തി ലഭിക്കട്ടെ. നിന്റെ ഹൃദയത്തിൽ സമാധാനവും നിന്റെ കുടുംബത്തിൽ സന്തോഷവും നിറയട്ടെ.", "soft golden sunrise over calm water"),
        ("Move Forward in Faith", "ചില വഴികൾ ഇന്ന് നിനക്ക് പ്രയാസമായി തോന്നാം. അതുകൊണ്ട് പ്രത്യാശ കൈവിടരുത്. ദൈവത്തോട് ജ്ഞാനത്തിനും ധൈര്യത്തിനും വേണ്ടി പ്രാർത്ഥിക്കൂ. നിന്റെ കഴിവിനുള്ളിൽ ചെയ്യാവുന്ന കാര്യങ്ങൾ ആത്മാർത്ഥമായി ചെയ്യുക; ഫലം അവന്റെ കരങ്ങളിൽ ഏൽപ്പിക്കുക. മറ്റുള്ളവരോട് കരുണ കാണിക്കാനും നല്ല വാക്കുകൾ പറയാനും മറക്കരുത്. ഇന്നത്തെ ഓരോ ചുവടും വിശ്വാസത്തോടെയും നന്ദിയോടെയും മുന്നോട്ട് വെക്കാൻ കർത്താവ് സഹായിക്കട്ടെ.", "sunlit path through a peaceful forest"),
        ("A Day Filled with Grace", "പ്രിയപ്പെട്ടവരേ, ഈ പ്രഭാതത്തിന് നന്ദി പറയാം. ജീവിതത്തിൽ എല്ലാം നമ്മുടെ ആഗ്രഹം പോലെ നടക്കണമെന്നില്ല. എങ്കിലും ദൈവത്തിന്റെ സ്നേഹം നമ്മെ കൈവിടുന്നില്ലെന്ന് ഓർക്കാം. മനസ്സിലെ ഭാരങ്ങൾ പ്രാർത്ഥനയിൽ സമർപ്പിക്കൂ. ഇന്ന് നിനക്ക് കാണുന്ന ഓരോ നല്ല കാര്യത്തിനും നന്ദി പറയൂ. നിന്റെ വാക്കുകൾ മറ്റൊരാൾക്ക് ആശ്വാസമാകട്ടെ; നിന്റെ പ്രവൃത്തികൾ സ്നേഹം പങ്കുവെക്കട്ടെ. കർത്താവിന്റെ കൃപ നിനക്കും കുടുംബത്തിനും ഉണ്ടാകട്ടെ.", "warm sunrise over a quiet village"),
        ("Trust in God", "ഇന്ന് എന്ത് സംഭവിക്കുമെന്ന് മുൻകൂട്ടി അറിയാൻ നമുക്ക് കഴിയില്ല. എന്നാൽ ഓരോ ദിവസവും ദൈവത്തിൽ ആശ്രയിച്ച് ആരംഭിക്കാം. ഭയം നിന്റെ തീരുമാനങ്ങളെ നിയന്ത്രിക്കാതിരിക്കട്ടെ. പ്രാർത്ഥനയിലൂടെ മനസ്സിന് ശാന്തി കണ്ടെത്തൂ; ജ്ഞാനത്തോടെ നിന്റെ ഉത്തരവാദിത്തങ്ങൾ നിറവേറ്റൂ. ക്ഷീണിച്ചിരിക്കുന്നവർക്ക് ആശ്വാസവും ആശങ്കപ്പെടുന്നവർക്ക് സമാധാനവും ലഭിക്കട്ടെ. നിന്റെ കുടുംബത്തെ സ്നേഹത്തിലും ഐക്യത്തിലും നയിക്കാൻ ദൈവം സഹായിക്കട്ടെ.", "sunrise illuminating a peaceful mountain landscape"),
        ("Begin with Gratitude", "ഒരു പുതിയ പ്രഭാതം ലഭിച്ചതിന് ആദ്യം നന്ദി പറയാം. നിനക്ക് ലഭിച്ച ചെറിയ അനുഗ്രഹങ്ങൾ പോലും ശ്രദ്ധിക്കൂ. ഇന്നലെ നടന്നതിനെക്കുറിച്ചുള്ള വിഷമം ഇന്നത്തെ സന്തോഷം കവർന്നെടുക്കാൻ അനുവദിക്കരുത്. നിന്റെ ആവശ്യങ്ങൾ ദൈവത്തോട് തുറന്നു പറയൂ; മറ്റുള്ളവരുടെ ആവശ്യങ്ങൾക്കായും പ്രാർത്ഥിക്കൂ. നല്ലത് ചെയ്യാനുള്ള അവസരങ്ങൾ തിരിച്ചറിയാനും സ്നേഹത്തോടെ പ്രതികരിക്കാനും നിനക്ക് മനസ്സ് ലഭിക്കട്ടെ. ഈ ദിവസം സമാധാനവും പ്രത്യാശയും നിറഞ്ഞതാകട്ടെ.", "bright morning sky above a peaceful garden"),
    ]
    fallback_title, narration, image = fallbacks[int(day) % len(fallbacks)]
    title = f"{fallback_title} {day}"
    key = f"fallback-blessing-{day}"
    print(f"Using reviewed Malayalam blessing fallback for {day}.", flush=True)
    return {
        "title_en": title,
        "narration": narration,
        "reference": "",
        "image": image,
        "hashtags": ["MalayalamChristian", "MorningBlessing", "ChristianMelodyHub"],
        "key": key,
    }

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
        # Speak sentence by sentence so long scripts are never cut short, then join with short pauses.
        parts=[x.strip() for x in re.split(r"(?<=[.!?।])\s+", text.strip()) if x.strip()]
        pieces=[]; buf=""
        for x in parts:
            if buf and len(buf)+len(x) > 140: pieces.append(buf); buf=x
            else: buf=(buf+" "+x).strip()
        if buf: pieces.append(buf)
        gap=np.zeros(int(24000*0.25),dtype=np.float32); audio_all=[]
        for piece in pieces:
            audio=self.model(piece,ref_audio_path=str(self.ref),ref_text=self.ref_text)
            if getattr(audio,"dtype",None)==np.int16: audio=audio.astype(np.float32)/32768.0
            audio_all += [np.asarray(audio,dtype=np.float32).flatten(), gap]
        sf.write(str(out),np.concatenate(audio_all[:-1]) if audio_all else gap,24000)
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
    for attempt in range(1,4):
        try:
            result=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(video),mimetype="video/mp4",resumable=True,chunksize=8*1024*1024)).execute(num_retries=3)
            break
        except OSError as exc:
            print(f"Upload connection problem (attempt {attempt}/3): {exc}",flush=True)
            if attempt==3: raise
            time.sleep(20*attempt); yt=youtube()
    print(f"{privacy.upper()} UPLOAD:",f"https://youtu.be/{result['id']}",flush=True)
    if kind in ("blessing", "prayer", "christmas"):
        try:
            import playlist_helper
            playlist_helper.add_to_playlist(result["id"], kind, yt)
        except Exception as exc:
            print("Playlist step skipped:", exc, flush=True)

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
    if kind in ("story", "christmas"): st["story_index"] += 1
    tmp=STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(STATE)
    print("Content progress saved.",flush=True)

if __name__=="__main__":
    main()
