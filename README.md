# Christian Melody Hub

This repository contains the Christian Melody Hub song-generation and YouTube upload workflow.

## Current workflow

- GitHub Actions workflow: `.github/workflows/cmh.yml`
- Bot: `cmh/bot.py`
- Dependencies: `cmh/requirements.txt`
- State: `cmh/state.json`
- Trigger: manual (`workflow_dispatch`) only
- Upload visibility: **Unlisted** for review

## Run

1. Open the repository's **Actions** tab.
2. Select **Christian Melody Hub - Unlisted test**.
3. Click **Run workflow** and choose the language.
4. Review the generated video in YouTube Studio. It remains Unlisted.

## Required GitHub configuration

Repository secrets used by the workflow:

- `GEMINI_API_KEY`
- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`
- `CMH_YOUTUBE_REFRESH_TOKEN`
- `HF_TOKEN` (optional, depending on access to the music-generation Space)

Repository variable:

- `YOUTUBE_CHANNEL_ID`

Do not commit API keys, OAuth secrets, refresh tokens, or other credentials to this repository.

The previous Popcorn Mollywood automation has been removed. The Christian Melody Hub workflow is the only workflow retained here. This repository cleanup does not modify any YouTube channels or videos.