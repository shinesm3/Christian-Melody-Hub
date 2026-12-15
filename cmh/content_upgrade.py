"""Additive Malayalam content rotation for Christian Melody Hub.

This module reuses the existing, tested rendering, IndicF5 narration and YouTube
channel-verification helpers in bot.py. It does not modify bot.py or its state.
"""
import json
import os
import re
from pathlib import Path

from bot import (
    CHANNEL, DONE, INBOX, build_short, request_json, run_song, upload_video,
)

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "content_upgrade_state.json"
WORK = Path("work_content_upgrade")
WORK.mkdir(exist_ok=True)

CATEGORIES = [
    "morning_prayer",
    "night_prayer",
    "bible_facts",
    "daily_bible_verse",
    "bible_story_60s",
    "original_worship_song",
]


def load_state():
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
    state.setdefault("next_category", 0)
    state.setdefault("titles", [])
    state.setdefault("scripts", [])
    state.setdefault("uploads", [])
    state.setdefault("songs", [])
    return state


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def choose_category(state):
    # Songs are only published when an original, rights-cleared MP3 + lyric
    # file has been placed in cmh/inbox. No AI-sung song is claimed or invented.
    start = int(state["next_category"]) % len(CATEGORIES)
    for offset in range(len(CATEGORIES)):
        index = (start + offset) % len(CATEGORIES)
        category = CATEGORIES[index]
        if category != "original_worship_song":
            state["next_category"] = (index + 1) % len(CATEGORIES)
            return category
        INBOX.mkdir(parents=True, exist_ok=True)
        if list(INBOX.glob("*.mp3")):
            state["next_category"] = (index + 1) % len(CATEGORIES)
            return category
    state["next_category"] = (start + 1) % len(CATEGORIES)
    return "daily_bible_verse"


def make_prompt(category, state):
    names = {
        "morning_prayer": "a hopeful morning prayer",
        "night_prayer": "a peaceful night prayer",
        "bible_facts": "one accurate and interesting Bible fact followed by a question for viewers",
        "daily_bible_verse": "a daily Bible verse reflection; give an accurate reference and a faithful Malayalam paraphrase, never fabricate a quotation",
        "bible_story_60s": "a self-contained Bible story retold in about 60 seconds, with an accurate Bible reference",
    }
    recent_titles = state.get("titles", [])[-30:]
    recent_scripts = state.get("scripts", [])[-20:]
    return f"""
Create one original Malayalam Christian YouTube Short for {CHANNEL}.
Category: {names[category]}.
Write the title and narration in natural Malayalam script.
Narration: 55-85 Malayalam words, suitable for approximately 40-60 seconds when spoken.
Use a warm, respectful, non-denominational tone and give viewers a meaningful takeaway.
IMPORTANT AUDIENCE ENGAGEMENT: The final spoken lines must contain the audience question
and a Malayalam invitation to comment. The question must also be returned in audience_question.
For Bible facts, the spoken narration must be a real quiz: state one clear question and exactly
three choices labelled A, B and C in Malayalam; do not reveal the correct answer in narration.
Return the correct choice, brief explanation and accurate Bible reference separately in quiz_answer
for internal tracking only; never put the answer in the public title or description.
For other categories, ask a simple question related to the prayer, story or verse.
For stories and verses, ask a simple comprehension or reflection question grounded in that content.
For prayers, ask viewers what they would like prayer for, without pressuring them to disclose
private or sensitive details.
For Bible facts, stories and verses, use only accurate Biblical details and references.
Do not invent quotations, chapter details, historical facts, promises of guaranteed healing,
wealth or outcomes. Do not copy songs, poems or copyrighted devotional text.
Avoid repeating these recent titles: {recent_titles}
Avoid repeating these recent narration scripts or their central idea: {recent_scripts}
Return only a JSON object with:
{{
 "title": "Malayalam title, maximum 70 characters",
 "reference": "accurate Bible reference or empty string",
 "spoken": "Malayalam narration ending with an audience question and comment invitation",
 "audience_question": "the Malayalam question asked to viewers",
 "quiz_answer": "for Bible facts only: correct choice A/B/C, brief explanation and supporting Bible reference; internal metadata only",
 "hashtags": ["Malayalam hashtag without #", "another hashtag"],
 "video_query": "two or three English words describing suitable nature footage"
}}
"""


def generate_content(category, state):
    content = request_json(make_prompt(category, state))
    title = str(content.get("title", "")).strip()
    spoken = str(content.get("spoken", "")).strip()
    if not title or not spoken:
        raise RuntimeError("Content generator returned an empty title or narration.")
    if not re.search(r"[\u0d00-\u0d7f]", title):
        raise RuntimeError("Generated title is not in Malayalam script.")
    if not re.search(r"[\u0d00-\u0d7f]", spoken):
        raise RuntimeError("Generated narration is not in Malayalam script.")
    normalize = lambda value: re.sub(r"\s+", "", value).casefold()
    if normalize(title) in {normalize(x) for x in state["titles"]}:
        raise RuntimeError("Duplicate title detected; upload stopped.")
    if normalize(spoken) in {normalize(x) for x in state["scripts"]}:
        raise RuntimeError("Duplicate narration detected; upload stopped.")
    content["title"] = title
    content["spoken"] = spoken
    content["reference"] = str(content.get("reference") or "").strip()
    content["audience_question"] = str(content.get("audience_question") or "").strip()
    if not content["audience_question"] or not re.search(r"[\\u0d00-\\u0d7f]", content["audience_question"]):
        raise RuntimeError("Audience question missing or not in Malayalam; upload stopped.")
    if content["audience_question"] not in spoken:
        raise RuntimeError("Audience question is not included in spoken narration; upload stopped.")
    # Accept natural Malayalam comment invitations across common word orders.
    # Keep the requirement meaningful: the narration must explicitly invite viewers
    # to write/share their response or leave a comment.
    comment_invitation_patterns = [
        r"(കമന്റ|കമന്റ്).{0,60}(എഴുത|ചെയ്യ|ഇടുക|പങ്കുവെ|അറിയിക്ക)",
        r"(അഭിപ്രായം|ഉത്തരം|മറുപടി).{0,60}(എഴുത|പങ്കുവെ|അറിയിക്ക|കമന്റ)",
        r"(എഴുതൂ|എഴുതുക|പങ്കുവെക്കൂ|പങ്കുവയ്ക്കൂ).{0,60}(കമന്റ|അഭിപ്രായം|ഉത്തരം)?",
        r"(കമന്റിൽ|കമന്റിലേക്ക്).{0,60}(എഴുതൂ|അറിയിക്കൂ|പങ്കുവെക്കൂ|ഉത്തരം)",
        r"(നിങ്ങളുടെ|താങ്കളുടെ).{0,40}(അഭിപ്രായം|ഉത്തരം|മറുപടി).{0,40}(എഴുതൂ|പങ്കുവെക്കൂ|അറിയിക്കൂ)",
    ]
    if not any(re.search(pattern, spoken) for pattern in comment_invitation_patterns):
        raise RuntimeError("Malayalam comment invitation missing from narration; upload stopped.")
    content["quiz_answer"] = str(content.get("quiz_answer") or "").strip()
    if category == "bible_facts":
        if not content["quiz_answer"]:
            raise RuntimeError("Bible quiz answer metadata missing; upload stopped.")
        for choice in ("A", "B", "C"):
            if not re.search(rf"(?m)^\s*{choice}[.)、:-]", spoken):
                raise RuntimeError(f"Bible quiz choice {choice} missing; upload stopped.")
        if re.search(r"(ശരിയുത്തരം|ഉത്തരം ഇതാണ്|correct answer)", spoken, re.IGNORECASE):
            raise RuntimeError("Bible quiz reveals its answer in narration; upload stopped.")
    content["hashtags"] = [
        str(x).strip().lstrip("#")
        for x in (content.get("hashtags") or [])
        if re.search(r"[\u0d00-\u0d7f]", str(x))
    ][:5] or ["ബൈബിൾ", "പ്രാർത്ഥന", "വിശ്വാസം"]
    content["video_query"] = str(content.get("video_query") or "nature sunrise")
    return content


def publish_short(category, content):
    video_path = WORK / "content_upgrade_short.mp4"
    lang = "Malayalam"
    # bot.build_short uses the approved IndicF5 reference and the existing
    # Pixabay/background fallback, captions, and audio mix.
    build_short(content, lang, video_path)
    tags = content["hashtags"] + ["Christian Melody Hub", "Malayalam Christian", "Shorts"]
    hashtags = " ".join("#" + re.sub(r"\s+", "", tag) for tag in content["hashtags"][:4])
    description = (
        f"{content['title']}\n\n{content['reference']}\n\n{content['spoken']}\n\n"
        "നിങ്ങളുടെ ഉത്തരം കമന്റിൽ എഴുതൂ! | Write your answer in the comments!\n"
        "മലയാളം ക്രിസ്തീയ സന്ദേശം | Christian Melody Hub\n\n"
        f"{hashtags} #ChristianMelodyHub #Shorts"
    )
    video_id = upload_video(
        video_path,
        f"{content['title']} #Shorts",
        description,
        tags,
        category="22",
    )
    return video_id


def main():
    state = load_state()
    category = choose_category(state)
    print(f"Selected Malayalam content category: {category}", flush=True)

    if category == "original_worship_song":
        # Existing uploader accepts a supplied MP3 + matching TXT lyrics.
        # It does not generate sung music. Files remain in inbox if upload fails.
        run_song(state)
        save_state(state)
        return

    content = generate_content(category, state)
    video_id = publish_short(category, content)
    state["titles"].append(content["title"])
    state["scripts"].append(content["spoken"])
    state["titles"] = state["titles"][-100:]
    state["scripts"] = state["scripts"][-50:]
    state["uploads"].append({
        "category": category,
        "title": content["title"],
        "video_id": video_id,
    })
    state["uploads"] = state["uploads"][-100:]
    save_state(state)
    print(
        f"Content upgrade upload complete ({category}): https://youtu.be/{video_id}",
        flush=True,
    )


if __name__ == "__main__":
    main()
