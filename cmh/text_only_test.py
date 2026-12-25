import json, os, traceback, inspect
from pathlib import Path
import ai_text
print("GEMINI MODELS", ai_text.gemini_models(os.environ["GEMINI_API_KEY"]))
print("GROQ MODELS", ai_text.groq_models(os.environ["GROQ_API_KEY"]))
bad = 0
def check(name, fn):
    global bad
    try:
        print("PASS", name, json.dumps(fn(), ensure_ascii=False)[:900], flush=True)
    except BaseException:
        bad += 1; print("FAIL", name); traceback.print_exc()
import weekly_content as w
st = json.loads(Path("cmh/evening_prayer_state.json").read_text())
def prayer():
    c = w.create_text("prayer", st); st["titles"].append(c["title_en"]); st["keys"].append(c["key"])
    assert not c["key"].startswith("fallback"), "stored prayer used"
    return c
for i in range(5): check(f"night prayer {i+1}", prayer)
check("groq alone", lambda: ai_text._ask_groq(ai_text.groq_models(os.environ["GROQ_API_KEY"])[0], os.environ["GROQ_API_KEY"], 'Return JSON {"ok": true}'))
import bible_mystery_test as m
sf = next(p for p in Path("cmh").glob("*mystery*state*.json"))
ms = json.loads(sf.read_text()); print("mystery history", sf, len(ms["episodes"]))
for i in range(2): check(f"bible mystery {i+1}", lambda: m.generate_episode(ms))
import kerala_church_story as k
cat = json.loads(Path("cmh/kerala_church_catalogue.json").read_text()) if Path("cmh/kerala_church_catalogue.json").exists() else None
print("church signature", inspect.signature(k.generate), type(cat))
if cat:
    items = cat if isinstance(cat, list) else cat.get("churches", [])
    check("church story", lambda: k.generate(items[-1]))
print("FAILED CHECKS:", bad); raise SystemExit(1 if bad else 0)
