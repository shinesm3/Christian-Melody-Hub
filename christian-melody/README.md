# Christian Melody Hub pilot

Manual-only Unlisted test on branch christian-melody-hub/setup. Popcorn Mollywood production files and workflows are not modified.

## What it does
- Gemini drafts original Malayalam worship lyrics.
- Official ElevenLabs Music API (model music_v2_5) generates a sung track.
- FFmpeg and Pillow render a basic 16:9 lyric video and thumbnail.
- The bot verifies the OAuth token belongs to the configured Christian Melody Hub channel ID.
- Upload privacy is hard-coded to Unlisted.

## Configure GitHub Actions
Add secrets:
- CMH_GEMINI_API_KEY
- CMH_ELEVENLABS_API_KEY (Music API requires a paid subscription)
- CMH_YT_CLIENT_ID
- CMH_YT_CLIENT_SECRET
- CMH_YT_REFRESH_TOKEN

Add repository variable:
- CMH_YT_CHANNEL_ID (channel ID, not @handle)

Never paste secrets into chat or commit them. OAuth refresh token must belong to Christian Melody Hub. A channel mismatch aborts upload.

## Run
Actions > Christian Melody Hub - Unlisted test > Run workflow. Manual only; no schedule is enabled.

## Limitations
- First pilot generates one Malayalam song per manual run; daily volume and two-hour Shorts schedule are not enabled yet.
- Lyrics are displayed with approximate evenly spaced timing, not word-level sync.
- Review Malayalam pronunciation with a fluent speaker before publishing.
- Check API pricing, YouTube quota and plan licensing before increasing volume.
