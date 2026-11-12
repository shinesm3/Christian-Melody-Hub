# Christian Melody Hub - GitHub Actions pilot

This workflow is deliberately manual-only. Each run generates one song and attempts one **Unlisted** YouTube upload. It never publishes publicly.

## Existing credentials reused
- `GEMINI_API_KEY`
- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`

## Christian Melody Hub-specific settings
Add this repository secret:
- `CMH_YOUTUBE_REFRESH_TOKEN`: OAuth refresh token authorized while selecting the Christian Melody Hub channel, with scope `https://www.googleapis.com/auth/youtube.upload`.

Add this repository variable:
- `CMH_YOUTUBE_CHANNEL_ID`: the channel ID (starts with UC), not the @handle.

Optional secret:
- `HF_TOKEN`: Hugging Face user token. The public Space may be callable without it; authentication can improve rate limits but does not guarantee free GPU capacity.

## Run
GitHub → Actions → **Christian Melody Hub - Unlisted test** → Run workflow → select English first.

## Music generation
Uses the public ACE-Step 1.5 Hugging Face Space through its Gradio API. Public Space availability, queue capacity, GPU quota, and endpoint changes are outside this repository's control. A failed generation must stop before YouTube upload.

## Important
- No schedule is enabled until the manual test succeeds.
- Upload privacy is hard-coded to `unlisted`.
- The code verifies the OAuth-authorized channel ID before upload and aborts if it does not match.
- The first English test is recommended. Malayalam singing quality must be reviewed separately.
- This pilot has not been proven against the live public Space; inspect the Actions log if its current API signature differs.
