# Christian Melody Hub - GPU-free GitHub Actions workflow

This repository runs a GPU-free devotional Short pipeline and a separate lyric-video uploader. All uploads remain **Unlisted** while `MODE=test`.

## What runs

- Five devotional Shorts per day, alternating English and Malayalam.
- Each Short uses Gemini (Groq fallback if configured), Edge TTS narration, FFmpeg captions/audio mixing, and a Pixabay nature-video background.
- If Pixabay is unavailable or not configured, the workflow uses a generated gradient background.
- One queued full-length lyric video is attempted daily. It uses an MP3 and matching TXT lyrics uploaded to `cmh/inbox/`. If no song is queued, the job exits successfully without uploading.
- No Hugging Face, ACE-Step, Gradio client, or external GPU is used.

## GitHub Actions secrets

Required:
- `GEMINI_API_KEY`
- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`
- `CMH_YOUTUBE_REFRESH_TOKEN`

Optional:
- `GROQ_API_KEY` - fallback text generation if Gemini is unavailable.
- `PIXABAY_API_KEY` - video backgrounds. Without it the bot uses a gradient background.
- `VOICE_EN` - optional Edge TTS voice override (default `en-US-AndrewNeural`).
- `VOICE_ML` - optional Malayalam Edge TTS voice override (default `ml-IN-SobhanaNeural`).

Repository variable:
- `YOUTUBE_CHANNEL_ID` - expected Christian Melody Hub channel ID. The script verifies the authenticated channel before uploading.

The YouTube OAuth refresh token must belong to Christian Melody Hub and have the YouTube upload scope. The bot aborts if the authenticated channel ID does not match the configured channel ID.

## Test manually

GitHub → Actions → **Christian Melody Hub - Unlisted test** → Run workflow. Choose:
- `short` to generate one devotional Short.
- `song` to process the next MP3/TXT pair from the inbox.

Uploads are hard-coded by workflow to `MODE=test`, which means Unlisted. Do not change this to `live` until you have reviewed the content and confirmed the correct channel.

## Queue a full worship song

Upload these two files to `cmh/inbox/`:
- `my-song.mp3`
- `my-song.txt`

The TXT file format is:
1. First line: video title.
2. Remaining lines: lyrics. Section labels such as `[Chorus]` are allowed and will appear in the lyric display as text; remove them if you do not want them shown.

After a confirmed upload, the workflow moves the MP3 and TXT files to `cmh/done/`. If the upload fails, the original files remain in the inbox.

You must have rights to use the song and background track, including any commercial-use rights needed for your channel.

## Schedule

The workflow attempts five Shorts per day and one song-inbox check per day. GitHub Actions cron is UTC and may start a few minutes late. You can change the schedule in `.github/workflows/cmh.yml`.

## Important notes

- Edge TTS and Pixabay are external services and can change availability or terms.
- A synthesized ambient sound bed is used when no MP3 is present in `cmh/assets/music/`; it is background ambience, not a sung worship song.
- Check Malayalam narration quality before approving public release.
- No public uploads are enabled by this workflow.
