# Instagram review pipeline

This is a separate, manual-approval-first Instagram preparation pipeline. The selected publishing mode is **B: publish only after you approve each Reel**. The existing YouTube Shorts workflow is not changed.

## Reel format and workflow

- Prepares up to four original Malayalam glamour, fashion and dance concepts per run.
- Target output: **30 seconds**, **9:16 vertical**, **1080 × 1920**, **30 fps**.
- The workflow can render MP4 review videos from media you supply in the repository:
  - `instagram_assets/reel_01/`
  - `instagram_assets/reel_02/`
  - `instagram_assets/reel_03/`
  - `instagram_assets/reel_04/`
- Put one or more video clips or images in the matching folder. Supported formats: MP4, MOV, M4V, WEBM, JPG, PNG and WEBP.
- Use only footage/images you own or are licensed to use. The renderer crops to a vertical frame, arranges supplied assets into a 30-second sequence, and adds optional Malayalam narration using Edge TTS.
- If a source folder is empty, the workflow creates the creative brief but skips that MP4. It does not generate or download footage.
- Completed review MP4s and JSON briefs are stored in a private GitHub Actions artifact for 7 days.\n- Each run also saves dated `.txt` and `.json` script files under `daily_scripts/YYYY-MM-DD/` and commits them to the repository automatically.

## Optional YouTube trend discovery

- If configured, the daily workflow searches recent, popular public YouTube video metadata for Malayalam fashion, glamour, dance and entertainment topics in India (last 21 days).
- This feature is optional. Without `YOUTUBE_API_KEY`, the workflow skips YouTube trend discovery and continues preparing the Instagram review queue.
- The key is only for researching YouTube metadata. It is **not** an Instagram publishing credential.
- The artifact may include `trend_discovery.json` with titles, channel names, dates and links. This is a research list for original concepts, not a video downloader.
- Use your own/commissioned footage or obtain explicit permission and a suitable licence before adding source media.

## Run and approve

1. Open **Actions → Popcorn Mollywood - Instagram Review Queue → Run workflow**.\n2. Generated scripts are committed under `daily_scripts/YYYY-MM-DD/`; open that folder in the repository to read them.
2. Choose a batch size between 1 and 4.
3. Add licensed source media to the matching `instagram_assets/reel_NN/` folders and commit it before running.
4. Download the private artifact `popcorn-instagram-review-<run number>`.
5. Watch each MP4 and review its Malayalam narration, caption and hashtags.
6. Only after you approve a specific Reel should it be sent to the Instagram publishing step. That publishing step is not enabled yet.

## Creative direction and rights

- Original fictional adult Malayali characters, aged 25+; tasteful glamour, fashion, saree, monsoon, resort and dance edits.
- Do not imitate a real actress, use celebrity likenesses/voices, or repost movie/Instagram clips or copyrighted film songs without permission.
- The Instagram reference link is a style direction only; the exact source page could not be inspected. This pipeline does not copy its content.

## Instagram publishing

Publishing is **not enabled yet**. The selected rule is manual approval for every Reel; no Reel should publish without your approval. To connect publishing, the account needs to be a Professional Creator or Business account, connected to a Facebook Page, with a Meta app and required Instagram Graph API permissions. Approved videos also need a secure, publicly reachable HTTPS media URL; GitHub Actions artifacts are private review files and are not a permanent media host. Add Meta credentials only as GitHub repository Actions secrets, never in chat or source code.

## Existing YouTube workflow

The existing YouTube Shorts workflow is intentionally untouched.


## GitHub approval workflow

After the daily script workflow has completed:

1. Open **Actions → Popcorn Mollywood - Reel Approval → Run workflow**.
2. Enter the date folder exactly as shown under `daily_scripts/` (for example, `2026-11-07`).
3. Select the Reel number (`01` to `04`).
4. Select **APPROVED** or **REJECTED**, then run the workflow.
5. The decision is recorded in `approvals/YYYY-MM-DD/reel_NN.json`.

This approval workflow only records your decision. It does not publish to Instagram. A future publishing workflow must check for an APPROVED decision and must not publish rejected or unreviewed Reels.


## Malayalam and Tamil soundtrack support

Place original music or tracks you are properly licensed to use in `instagram_assets/music/`. Supported formats: MP3, WAV, M4A, AAC, OGG and FLAC. The renderer cycles through available tracks across Reels, loops/trims each to 30 seconds, and mixes it under Malayalam narration at a lower volume.

The workflow does not search for, download, or attach popular Malayalam/Tamil film songs automatically. Only use commercial songs when you have the required rights for Instagram use; otherwise use original music or tracks whose licence explicitly allows social-media use.


## Daily Malayalam and Tamil music trend research

- The daily Instagram workflow now runs `music_trends.py` and saves `music_trends.json` in the private run artifact and the dated `daily_scripts/YYYY-MM-DD/` folder.
- It reads public Apple Music India Top 100 chart metadata and keeps tracks it can reasonably identify as Malayalam or Tamil from genre and artist metadata. This is a shortlist, not a complete language-specific chart.
- Each candidate includes its chart rank, title, artist and track link, with `CHECK_IN_INSTAGRAM_MUSIC_LIBRARY` and `NOT_LICENSE_VERIFIED` statuses.
- The workflow never downloads, embeds, or automatically selects a commercial song. Check availability in Instagram's music library and confirm the intended use is permitted before selecting one.
- If the chart source is unavailable or no language matches are detected, the JSON reports that status instead of inventing recommendations.
