# Christian Melody Hub - Malayalam-only test workflow

This repository currently supports **Malayalam-only** devotional Shorts and lyric-video uploads. Uploads remain **Unlisted** while `MODE=test`.

## Current capabilities

- Manual GitHub Actions runs only; scheduled publishing is paused.
- Choose `short` to generate one Malayalam devotional Short using Gemini (Groq fallback if configured), Malayalam Edge TTS narration, FFmpeg captions/audio mixing, and a Pixabay nature-video background.
- Choose `song` to create and upload one lyric video from a Malayalam MP3 and its matching TXT lyrics file in `cmh/inbox/`.
- The song workflow does **not** generate sung music. You must supply the original song MP3 and Malayalam lyrics.
- Malayalam script checks block Shorts or song lyric uploads when the required Malayalam text is missing.
- The YouTube API channel-ID check remains enabled and blocks uploads if OAuth is connected to a different channel.

## GitHub Actions secrets

Required:
- `GEMINI_API_KEY`
- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`
- `CMH_YOUTUBE_REFRESH_TOKEN`

Optional:
- `GROQ_API_KEY` - fallback text generation if Gemini is unavailable.
- `PIXABAY_API_KEY` - video backgrounds. Without it the bot uses a generated gradient background.
- `VOICE_ML` - optional Malayalam Edge TTS voice override (default `ml-IN-SobhanaNeural`).

Repository variable:
- `YOUTUBE_CHANNEL_ID` - expected Christian Melody Hub channel ID. The script verifies the authenticated channel before uploading.

## Test manually

GitHub → Actions → **Christian Melody Hub - Unlisted test** → Run workflow. Choose:
- `short` to generate and upload one Malayalam devotional Short.
- `song` to process the next Malayalam MP3/TXT pair from the inbox.

The workflow sets `MODE=test`, which means Unlisted. Keep this setting until you have reviewed the results. Do not remove the channel-ID verification.

## Queue a Malayalam song lyric video

Upload these two files to `cmh/inbox/`:
- `my-song.mp3`
- `my-song.txt`

The TXT file format:
1. First line: song title (Malayalam preferred).
2. Remaining lines: Malayalam lyrics.

After a confirmed upload, the workflow moves both files to `cmh/done/`. If upload fails, the originals remain in the inbox.

## Important limitation

The current workflow does not yet create AI-sung Malayalam songs or automatically produce 2–3 new full songs per day. GitHub Actions runners do not include a GPU, and the current bot only creates spoken devotional Shorts and lyric videos from supplied MP3s. We must add and test a separate music-generation step before claiming that full-song automation is ready.

Use only original music/lyrics or material for which you have the necessary publishing and commercial-use rights.


## Private voice-reference transcription test

The `voice-transcribe` workflow option uses Groq Whisper (`whisper-large-v3-turbo`) to create a Malayalam transcript from a voice-reference recording. The audio is passed through a GitHub Actions secret and is **not committed to the repository**. The transcript is uploaded as a private Actions artifact for 7 days; review and correct it before any voice-cloning use.

One-time setup:
1. Convert the user's OGG recording to a Base64 string locally. On Windows PowerShell:
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\\path\\to\\voice.ogg")) | Set-Clipboard
   ```
2. In GitHub, open Settings → Secrets and variables → Actions → New repository secret.
3. Create `VOICE_REFERENCE_BASE64` and paste the Base64 value.
4. Ensure `GROQ_API_KEY` is configured.
5. Open Actions → Christian Melody Hub - Unlisted test → Run workflow → choose `voice-transcribe`.
6. Download the `christian-melody-hub-voice-reference-transcript` artifact and check the Malayalam text.

This option only transcribes the reference recording. It does not upload to YouTube or generate cloned speech. Keep the audio and transcript private, and do not use the transcript for cloning until it has been checked for accuracy.
