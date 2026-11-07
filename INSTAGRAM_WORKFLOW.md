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
- Pixabay stock footage is generic: it does not guarantee a real Malayalam actress, Nayanthara, or any specific person. Review each downloaded clip and its Pixabay licence before publishing. The renderer crops the selected assets to a vertical frame, arranges them into a 30-second sequence, and adds optional Malayalam narration using Edge TTS.
- The workflow can automatically search Pixabay using the `PIXABAY_API_KEY` repository secret and download up to three generic stock clips per Reel into the matching folder. Pixabay search results are cached for 24 hours to reduce API requests. If the key is missing or no suitable clips are returned, the workflow creates the brief and skips the MP4.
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
6. After approval is recorded, use the separate **Popcorn Mollywood - Publish Approved Instagram Reel** workflow. It requires an additional explicit publish confirmation.

## Creative direction and rights

- Original fictional adult Malayali characters, aged 25+; tasteful glamour, fashion, saree, monsoon, resort and dance edits.
- Do not imitate a real actress, use celebrity likenesses/voices, or repost movie/Instagram clips or copyrighted film songs without permission.
- The Instagram reference link is a style direction only; the exact source page could not be inspected. This pipeline does not copy its content.

## Instagram publishing

Publishing is configured as a separate manual workflow. Each Reel must have an APPROVED record and a second explicit publish confirmation. Approved videos are uploaded to Cloudinary for public HTTPS delivery before Instagram fetches them. Keep Meta and Cloudinary credentials only in GitHub Actions secrets.

## Existing YouTube workflow

The existing YouTube Shorts workflow is intentionally untouched.


## GitHub approval workflow

After the daily script workflow has completed:

1. Open **Actions → Popcorn Mollywood - Reel Approval → Run workflow**.
2. Enter the Reel date and Reel number.
3. Enter the **source review run number** shown in the Actions run list for the exact artifact you watched.
4. Select **APPROVED** or **REJECTED**, then run the workflow.
5. The decision is recorded under `approvals/YYYY-MM-DD/run_RUN_NUMBER/reel_NN.json`, so approval cannot carry over to another two-hour run. If approved, it still does not publish automatically; run the separate publisher workflow and confirm publication.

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



## Two-hour preparation schedule

- The Instagram review workflow is scheduled with GitHub Actions cron `0 */2 * * *` (UTC), which is every two hours. GitHub may start scheduled jobs a little later than the exact minute.
- Each scheduled run prepares one review brief and checks music-trend metadata. Manual workflow runs can still prepare a batch of 1–4.
- **Every Reel remains manual-approval-only.** The scheduled workflow never publishes to Instagram. Publishing still requires an APPROVED record and the separate explicit publish confirmation.
- The renderer creates an MP4 when Pixabay stock clips or other authorised source media are present in the matching `instagram_assets/reel_NN/` folder. It does not source real actress footage or generate complete moving scenes from a text prompt. If Pixabay is unavailable or returns no clips, a scheduled run creates the brief and trend metadata but skips the MP4.
- Original/licensed audio or Malayalam narration is required for a rendered MP4. Commercial film songs are not automatically downloaded or embedded.

# Instagram publishing addendum

## Publishing an approved Reel

The separate workflow **Popcorn Mollywood - Publish Approved Instagram Reel** publishes one Reel only when all of these checks pass:

- The selected date, Reel number and source run number have a matching `approvals/YYYY-MM-DD/run_RUN_NUMBER/reel_NN.json` record with `decision: APPROVED`.
- The operator checks the workflow's explicit **Publish confirmation** box.
- The selected source review run still has its private review artifact (review artifacts expire after 7 days).
- The artifact contains exactly one matching MP4 and its matching JSON caption brief.
- The video passes 1080x1920 H.264/AAC and duration validation.
- No `published/YYYY-MM-DD/reel_NN.json` record already exists.

The workflow uploads the video to Cloudinary, waits for Instagram processing to finish, then publishes the Reel. It records the Instagram media ID in `published/` to block a second publication attempt for the same Reel.

## Additional GitHub Actions secrets required

The Instagram credentials already configured are:

- `INSTAGRAM_ACCESS_TOKEN`
- `INSTAGRAM_USER_ID`

Before publishing can run, add these Cloudinary secrets in **Settings → Secrets and variables → Actions**:

- `CLOUDINARY_CLOUD_NAME`
- `CLOUDINARY_API_KEY`
- `CLOUDINARY_API_SECRET`

Cloudinary is used as public HTTPS video hosting because Instagram must fetch the MP4 from a publicly reachable URL; GitHub Actions artifacts are private. Keep the Cloudinary API secret in GitHub Actions secrets only.

Cloudinary account setup: create an account, open the Console/API Keys page, and copy the cloud name, API key and API secret into the three repository secrets above. Do not paste them into chat or commit them to the repository.

## Running the publisher

1. Run **Actions → Popcorn Mollywood - Instagram Review Queue** and note its run ID and run number from the run page/URL and Actions list.
2. Download and watch the review artifact. Confirm the correct MP4 and caption.
3. Run **Actions → Popcorn Mollywood - Reel Approval**, select the date and Reel number, enter the exact source review run number, and choose **APPROVED**.
4. Run **Actions → Popcorn Mollywood - Publish Approved Instagram Reel**.
5. Enter the same date and Reel number, plus the source review run ID and run number.
6. Check **I have watched this Reel and approve publishing it to Instagram**, then run the workflow.

The source review artifact must still be available (7-day retention). The publisher does not publish automatically after approval; it requires this separate, explicit publish confirmation. The existing YouTube workflow is unchanged.

## API and rights notes

- This publisher uses the Instagram Login token and `graph.instagram.com` API host. It does not use the Facebook Login `graph.facebook.com` token flow.
- Only publish footage, narration and music you own or are licensed to use on Instagram.
- Instagram token validity and refresh requirements are controlled by Meta. Refresh/replace the token in GitHub Actions secrets if Meta reports it expired or invalid.
- A successful workflow run records the Instagram media ID. If a request times out after Instagram may have published, check the account before retrying to avoid duplicates.


## Pixabay stock footage integration

- Add the Pixabay API key as the repository Actions secret named `PIXABAY_API_KEY`. Never place the key in source code or chat.
- The scheduled review workflow makes a small number of Pixabay video-search requests and caches each query result for 24 hours in `pixabay_cache.json`.
- It downloads up to three stock clips for each Reel into `instagram_assets/reel_NN/`; the existing renderer combines them into the 30-second vertical review MP4.
- Stock footage is generic and must not be labelled as a specific actress or celebrity. Review every clip for suitability and licence restrictions before approval.
- Pixabay API limits and licence terms apply. This automation is deliberately limited; do not use it for bulk harvesting or standalone redistribution. See [Pixabay API documentation](https://pixabay.com/api/docs/) and [Pixabay Content License](https://pixabay.com/service/license-summary/).
