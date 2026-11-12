# Christian Melody Hub — isolated development

This folder is being developed on branch `christian-melody-hub/setup`.

## Scope
- Original Malayalam and English Christian worship songs.
- Children's Bible songs, hymns, prayer music, and lyric videos.
- Human review before any public release.
- First YouTube test must be **Unlisted**.

## Safety and channel isolation
- Do not modify the existing Popcorn Mollywood workflow, bot, secrets, or state.
- Use separate `CHM_*` credentials and a separately verified YouTube OAuth identity.
- Before any upload, verify `channels.list(mine=true)` resolves to Christian Melody Hub and matches the configured channel ID.
- Upload privacy is hard-coded to `unlisted` for the initial test. Do not change it to public without explicit approval.

## Current status
- Channel branding and channel SEO have been configured by the channel owner.
- Dedicated GitHub branch created.
- First original Malayalam lyric draft and music-generation brief are in `christian-melody/first-song-malayalam.md`.
- Audio generation, video rendering, and upload are **not complete**.

## Important production constraint
The current GitHub Actions runner is CPU-only and the repository does not contain a verified licensed singing-voice/music-generation service or a finished audio master. Do not substitute spoken TTS over a loop and label it a sung worship song. Do not use a commercial recording or an unlicensed instrumental. Generate and review an original vocal master using a suitable licensed music-generation environment first, then render the lyric video and upload it as Unlisted.

## Next technical steps
1. Select and validate an open-source or otherwise properly licensed singing-music generation runtime that can produce Malayalam vocals.
2. Generate and quality-check the first audio master.
3. Render a 16:9 lyric video and thumbnail from the approved master.
4. Add separate GitHub Actions secrets/variables prefixed `CHM_`; never reuse Popcorn Mollywood's YouTube refresh token without a fresh channel identity check.
5. Run a manual upload with privacy fixed to `unlisted`, then review it in YouTube Studio.
