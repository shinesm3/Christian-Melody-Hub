# Popcorn Mollywood - automated Manglish YouTube Shorts

This starter project creates short, typography-based 9:16 videos about publicly reported Malayalam actress entertainment updates. Titles and on-screen captions are Manglish (Latin letters). The voiceover uses a Malayalam TTS voice and Malayalam-script narration generated from the same story.

## Safety and editorial behaviour

- Sources are the Malayalam Filmibeat gossip/news feeds and Oneindia Malayalam cinema/movie-news feeds.
- The first-pass filter uses the editable `ACTRESS_KEYWORDS` list in `bot.py`.
- Gemini checks whether the story is specifically about a Malayalam actress and whether the supplied RSS summary supports a fair update.
- It skips thin stories and instructs the model not to present rumours, private-life allegations, invented details, or anonymous claims as facts.
- The video uses original text cards, not film clips, celebrity photographs, or unlicensed music.
- YouTube uploads are **UNLISTED** by default. Review them before changing the workflow to `VIDEO_PRIVACY: public`.
- The bot attempts at most one upload per workflow run and has a default daily limit of four.

This automation is not a substitute for human editorial review. RSS summaries can be incomplete or wrong. Check every unlisted video and the linked source before making it public.

## Files

- `bot.py` - RSS filtering, Gemini script generation, Malayalam TTS, video rendering, YouTube upload.
- `authorize_youtube.py` - one-time local OAuth authorization and channel ID check.
- `requirements.txt` - Python packages.
- `.gitignore` - prevents local credentials and rendered media from being committed.
- `.github/workflows/popcorn.yml` - two-hour GitHub Actions schedule.
- `state/posted.json` - links already uploaded.
- `state/daily_count.json` - upload counter in India time.

## 1. Create a Gemini API key

1. Open https://aistudio.google.com/app/apikey
2. Create an API key.
3. In the repository, open **Settings -> Secrets and variables -> Actions -> New repository secret**.
4. Create secret `GEMINI_API_KEY` with the key as its value.

The default model is `gemini-3.8-flash`, currently listed as a stable Gemini API model. To change it, add a repository variable named `GEMINI_MODEL` and set it to a model available to your Gemini API project.

## 2. Enable YouTube Data API and create OAuth credentials

1. Open https://console.cloud.google.com/ and create/select a Google Cloud project.
2. Enable **YouTube Data API v3** for that project.
3. Configure the OAuth consent screen for your Google account. Add your account as a test user if the app is in Testing mode.
4. Create an OAuth client ID with application type **Desktop app**.
5. Download the JSON file and save it locally in this project folder as `client_secret.json`.
6. Install the local authorization dependencies: `python -m pip install google-auth-oauthlib google-api-python-client`.
7. Run: `python authorize_youtube.py`.
8. In the browser, sign in to the Google account/channel manager for **Popcorn Mollywood** and approve YouTube access.
9. The script prints the channel name and channel ID, then creates `token.pickle`. It stops if the OAuth login returns more than one channel. Confirm that the single printed channel is Popcorn Mollywood before proceeding.

To find/confirm the channel ID, open YouTube Studio for Popcorn Mollywood and go to **Settings -> Channel -> Advanced settings**. The channel ID must match the value printed by `authorize_youtube.py`.

## 3. Add GitHub Actions secrets and variable

Go to repository **Settings -> Secrets and variables -> Actions**.

Create these repository secrets:

- `GEMINI_API_KEY` - your Gemini API key.
- `CLIENT_SECRET_JSON` - the complete contents of local `client_secret.json`.
- `TOKEN_PICKLE_B64` - Base64 content of local `token.pickle`.

On Windows PowerShell, from this project folder, run the following command to copy the Base64 value to your clipboard:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("token.pickle")) | Set-Clipboard
```

Paste the clipboard contents as the value of `TOKEN_PICKLE_B64`.

Create a repository **variable** (not secret) named `YOUTUBE_CHANNEL_ID` and set it to the channel ID printed by `authorize_youtube.py`.

Never paste API keys, OAuth JSON, or `token.pickle` into chat or commit them to the repository.

## 4. Test the workflow

1. Open the repository **Actions** tab.
2. Select **Popcorn Mollywood**.
3. Click **Run workflow**.
4. Open the run and check the logs.
5. The initial upload is **Unlisted**. Review the generated narration, captions, source link, and channel before making the video public.

Only after reviewing test uploads, edit `.github/workflows/popcorn.yml` and change `VIDEO_PRIVACY: unlisted` to `VIDEO_PRIVACY: public`.

## 5. Schedule

The workflow runs every two hours using UTC cron (`17 */2 * * *`) and can also be started manually. GitHub scheduled runs can start late; they are not guaranteed to execute at the exact minute.

## Customise actress names and sources

Edit `ACTRESS_KEYWORDS` and `FEED_URLS` near the top of `bot.py`. RSS source availability and feed contents can change. The bot uses a first-pass name filter; new stories may be missed when a headline uses a nickname or only Malayalam-script spelling.

## OAuth note

Google documents that OAuth refresh tokens issued to an external app whose consent screen is in **Testing** can expire after seven days. For long-running automation, review the OAuth publishing status and Google's current verification requirements. If the token expires, run `authorize_youtube.py` again and replace `TOKEN_PICKLE_B64`.