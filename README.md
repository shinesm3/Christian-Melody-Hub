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

## Daily Malayalam Bible Quiz Shorts

The `.github/workflows/cmh-quiz-short.yml` workflow uploads one quiz Short each day at **8:00 AM India time**. Scheduled uploads are public. Manual runs remain Unlisted by default and can be changed to Public from the Actions form. GitHub's scheduled runs may start a little later during busy periods.

The workflow uses the existing cloned voice reference and stores quiz progress in `cmh/quiz_state.json`. Keep the reference audio and credentials in repository secrets; do not commit them.

The previous Popcorn Mollywood automation has been removed. This repository cleanup does not modify any YouTube channels or videos.

