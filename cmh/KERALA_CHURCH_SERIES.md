# Kerala Church Stories: local pilot workflow

This is a preview-only pipeline for a Malayalam animated Shorts series about Kerala church history. It uses the existing IndicF5 cloned voice settings and leaves YouTube and all existing workflows untouched.

## Editorial and production workflow

1. Add one church to `kerala_churches.json` only after adding reliable source links and a short list of claims supported by those sources. Mark tradition, uncertainty, and conflicting dates explicitly.
2. The script chooses the next unused curated church. It asks the configured text model to write a short Malayalam narration and four scene-specific illustration prompts using only the approved facts.
3. It checks Malayalam text, scene count, scene order, and that the scene narration matches the full narration.
4. It creates four vertical illustrations, renders captions and gentle camera movement, and narrates each scene with the existing IndicF5 clone. A missing clone or failed image quality check stops the render.
5. It writes a 1080x1920 MP4 and a `review_packet.json` containing the narration, church details, source links, voice, and duration. No YouTube upload or GitHub update is performed.
6. After you approve the actual preview, the upload and recurring schedule can be designed as a separate change. The upload version should store a church ID only after YouTube confirms success, so future runs skip it.

The first curated pilot is St. Francis Church in Fort Kochi. The initial claims are sourced from [Kerala Tourism](https://www.keralatourism.org/kochi/st-francis-church.php) and [Kerala Tourism's Fort Kochi church page](https://www.keralatourism.org/destination/st-francis-church-kochi/167/). The bank currently contains only this pilot; a genuinely non-repeating statewide series needs additional verified entries before it can continue automatically.

## Local preview on Windows

From the repository folder, with the local quiz environment activated and `ffmpeg` on `PATH`:

```powershell
$env:GEMINI_API_KEY = "your-local-key"
$env:POLLINATIONS_API_KEY = "your-local-key"
python cmh\kerala_church_story.py --preview
```

The existing `.env.local` voice settings are loaded automatically. The same IndicF5 voice reference and transcript must already be configured there, Hugging Face access must be accepted, and the local packages used by `quiz_short.py` must be installed. Add `GEMINI_API_KEY` and `POLLINATIONS_API_KEY` to `.env.local` (the names are listed in `.env.local.example`). Keys stay on your PC; never paste them into chat or commit them.

Output: `work_kerala_church/kerala_church_story_preview.mp4` and `work_kerala_church/review_packet.json`.

To explicitly preview a particular church again, pass its ID:

```powershell
python cmh\kerala_church_story.py --preview --church-id st-francis-fort-kochi
```

