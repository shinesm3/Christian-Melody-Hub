# Instagram review pipeline

This is a separate, manual-review-first Instagram preparation pipeline. It does not change the existing YouTube workflow.

## Reel format and workflow

- Prepares up to four original Malayalam glamour, fashion and dance concepts per run.
- Target output: **30 seconds**, **9:16 vertical**, **1080 × 1920**, **30 fps**.
- The workflow can render MP4 review videos from media you supply in the repository:
  - `instagram_assets/reel_01/`
  - `instagram_assets/reel_02/`
  - `instagram_assets/reel_03/`
  - `instagram_assets/reel_04/`
- Put one or more video clips or images in the matching folder. Supported formats: MP4, MOV, M4V, WEBM, JPG, PNG and WEBP.
- Use only footage/images you own or are licensed to use. The renderer crops to a vertical frame, arranges the supplied assets into a 30-second sequence, and adds optional Malayalam narration using Edge TTS.
- If a source folder is empty, the workflow creates the creative brief but skips that MP4. It does not invent or download footage.
- Completed review MP4s and JSON briefs are stored in a private GitHub Actions artifact for 7 days.

## YouTube trend discovery\n\n- The daily workflow searches recent, popular public YouTube video metadata for Malayalam fashion, glamour, dance and entertainment topics in India (last 21 days).\n- Add a YouTube Data API key as the repository Actions secret `YOUTUBE_API_KEY`. Create it in Google Cloud Console with YouTube Data API v3 enabled. Never paste the key into chat or commit it.\n- The private artifact includes `trend_discovery.json` with titles, channel names, dates and links. It is a research list for creating original concepts, not a video downloader.\n- The workflow does not fetch video/audio files from YouTube. Public availability or a Creative Commons label does not by itself grant permission for every reuse, and automated downloading/reposting can violate creator rights or platform terms. Use your own/commissioned footage or obtain explicit permission and a suitable licence before adding source media.\n\n## Run and review

1. Open **Actions → Popcorn Mollywood - Instagram Review Queue → Run workflow**.
2. Choose a batch size between 1 and 4.
3. Add licensed source media to the matching `instagram_assets/reel_NN/` folders and commit it to the repository before running.
4. Download the private artifact `popcorn-instagram-review-<run number>`.
5. Watch each MP4 and review the Malayalam narration, caption and hashtags. Nothing is published automatically.

## Creative direction and rights

- Original fictional adult Malayali characters, aged 25+; tasteful glamour, fashion, saree, monsoon, resort and dance edits.
- Do not imitate a real actress, use celebrity likenesses/voices, or download movie/Instagram clips or copyrighted film songs without permission.
- The Instagram reference link is a style direction only; the exact source page could not be inspected. This pipeline does not copy its content.

## Instagram publishing

Publishing remains disabled. To enable it later, the account needs to be a Professional Creator or Business account, connected to a Facebook Page, with a Meta app and the required Instagram Graph API permissions. Approved videos also need a secure, publicly reachable HTTPS media URL; GitHub Actions artifacts are private review files and are not a permanent media host. Add Meta credentials only as GitHub repository Actions secrets, never in chat or source code. Any future publishing step must require explicit manual approval per Reel.

## Existing YouTube workflow

The existing YouTube workflow is intentionally untouched.
