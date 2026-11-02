# Popcorn Mollywood - automated Manglish YouTube Shorts

This project creates typography-based 9:16 videos about publicly reported Malayalam actress entertainment updates. Titles and on-screen captions are Manglish (Malayalam written with Latin letters). The voiceover is spoken Malayalam using a Malayalam TTS voice.

**The bot runs in GitHub Actions. Your laptop does not need to run or stay on.** The one-time YouTube permission is granted through a browser. Video generation, scheduling and uploads then run in GitHub's cloud.

## Editorial and publishing safeguards

- RSS sources: Malayalam Filmibeat and OneIndia Malayalam entertainment feeds.
- The English actress-name list in `bot.py` prioritizes known-name matches, but it does not discard Malayalam-script headlines.
- Gemini screens candidate headlines and summaries (which may be in Malayalam script) for Malayalam-actress relevance before creating a script.
- The prompt tells Gemini not to invent facts or present unconfirmed personal-life rumours and allegations as established facts.
- Videos use original text cards, not film clips, celebrity photos, or unlicensed music.
- Upload visibility is **Unlisted** by default. Review videos before changing the workflow to Public.
- Maximum one upload per workflow run and four uploads per India calendar day by default.

RSS feeds: Filmibeat Malayalam (`https://www.filmibeat.com/rss/feeds/malayalam-fb.xml`) and OneIndia Malayalam Cinema / Movie News feeds. RSS availability and publisher access controls can change. RSS summaries may be incomplete. Review every Unlisted video and its source before publishing publicly.

## Files

- `bot.py` - story filtering, Gemini script, Malayalam voiceover, video rendering, YouTube upload.
- `requirements.txt` - Python packages.
- `.gitignore` - excludes local credentials and rendered media.
- `.github/workflows/popcorn.yml` - two-hour GitHub Actions schedule.
- `state/posted.json` and `state/daily_count.json` - duplicate and daily upload state.

## 1. Gemini

You already have a Gemini key. Add it as repository secret `GEMINI_API_KEY` under **Settings -> Secrets and variables -> Actions**.

The default model is `gemini-3.8-flash`. You can override it with repository variable `GEMINI_MODEL` if needed.

## 2. Create a browser-based YouTube OAuth client

No laptop Python, script execution or local token file is needed.

1. Open https://console.cloud.google.com/ and select the Google Cloud project used for Breach Wire, if you prefer to reuse it.
2. Confirm **YouTube Data API v3** is enabled.
3. Open **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID**.
4. Choose **Web application**.
5. Give it a name such as `Popcorn Mollywood GitHub Automation`.
6. Under **Authorized redirect URIs**, add exactly: `https://developers.google.com/oauthplayground`.
7. Create the client and keep the client ID and client secret private.
8. If the OAuth consent screen is External and in Testing mode, add your Google account as a test user. Google may show an unverified-app warning during testing.

You may use the same Google account as Breach Wire. The OAuth grant must resolve to Popcorn Mollywood as the YouTube channel identity. If it resolves to another channel, stop.

## 3. Generate a refresh token in your browser

1. Open https://developers.google.com/oauthplayground/
2. Click the settings/gear icon.
3. Enable **Use your own OAuth credentials**.
4. Paste the Web application OAuth Client ID and Client Secret.
5. Set access type to **Offline** and force a fresh consent/account selection.
6. In **Input your own scopes**, enter these scopes separated by a space:

   `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly`

7. Click **Authorize APIs**. Sign in with the Google account that manages Popcorn Mollywood. If Google/YouTube presents a channel or Brand Account selector, choose **Popcorn Mollywood**, not Breach Wire.
8. Click **Exchange authorization code for tokens**.
9. Copy the **Refresh token** value. Never send it in chat or put it in a normal repository file.

### Verify the channel before enabling uploads

In OAuth Playground Step 3, make a GET request to:

`https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true&maxResults=50`

The response must show Popcorn Mollywood and its exact channel ID. If it shows Breach Wire, another channel, or an unexpected set of channels, stop and resolve the channel identity before proceeding. The YouTube upload API uses the channel identity associated with the OAuth authorization; the video insert request does not accept a target channel ID.

## 4. Add GitHub secrets and variable

Go to repository **Settings -> Secrets and variables -> Actions**.

Create these repository secrets:

- `GEMINI_API_KEY` - your existing Gemini key.
- `GOOGLE_OAUTH_CLIENT_ID` - Web application OAuth client ID.
- `GOOGLE_OAUTH_CLIENT_SECRET` - Web application OAuth client secret.
- `YOUTUBE_REFRESH_TOKEN` - refresh token from OAuth Playground.

Create this repository **variable**:

- `YOUTUBE_CHANNEL_ID` - exact Popcorn Mollywood channel ID returned by the verification request.

Never paste API keys, client secrets or refresh tokens into chat or commit them to the repository.

## 5. Test

1. Open the repository **Actions** tab.
2. Select **Popcorn Mollywood** and click **Run workflow**.
3. Check the logs. The bot refreshes its credentials and verifies the authorized channel ID before uploading.
4. The initial videos are **Unlisted**. Review the story, narration, captions, source attribution and destination channel in YouTube Studio.

Only after reviewing test uploads should you change `VIDEO_PRIVACY: unlisted` to `VIDEO_PRIVACY: public` in `.github/workflows/popcorn.yml`.

## 6. Schedule

GitHub Actions runs the workflow every two hours using UTC cron (`17 */2 * * *`). It can also be run manually. Scheduled runs may start late.

## Customise actress names and sources

Edit `ACTRESS_KEYWORDS` and `FEED_URLS` near the top of `bot.py`. Feed availability can change, and name-only filtering can miss headlines that use nicknames or Malayalam-script-only spellings.


## OAuth refresh-token lifetime - important

Google documents that refresh tokens for an External OAuth app in **Testing** expire after 7 days when non-basic scopes such as YouTube access are requested. For long-term automation, review Google's OAuth publishing and verification requirements and publish the consent screen to Production where appropriate; requested scopes may require verification. The OAuth Playground's shared default client may revoke refresh tokens after 24 hours, so always select **Use your own OAuth credentials**. Google may also revoke refresh tokens after user revocation, security changes, or other account policies. If refresh fails, repeat browser authorization and replace the `YOUTUBE_REFRESH_TOKEN` secret.
