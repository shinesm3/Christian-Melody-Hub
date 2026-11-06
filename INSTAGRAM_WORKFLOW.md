# Instagram review pipeline

This is a **separate, manual-review-first** Instagram preparation pipeline. It does not change the existing YouTube workflow.

## Current behaviour

- Runs once per day to prepare up to four original Malayalam glamour, fashion and dance Reel concepts, or manually from GitHub Actions.
- Uses Gemini (preferred) or Groq (fallback) for Malayalam scripts/captions when their existing repository secrets are configured.
- Creates a private GitHub Actions artifact containing JSON review packages.
- Does **not** upload anything to Instagram.
- Does **not** download movie footage, celebrity clips, celebrity photographs, or copyrighted songs.
- All depicted characters are fictional adult Malayali women aged 25+. Content focuses on tasteful glamour, fashion and dance. Do not reproduce a real actress's likeness or voice.

## Run and review

1. Open **Actions → Popcorn Mollywood - Instagram Review Queue → Run workflow**.
2. Choose a batch size between 1 and 4.
3. Open the completed run and download the artifact named `popcorn-instagram-review-<run number>`.
4. Review each JSON package. It contains a Malayalam narration draft, glamour/fashion caption, hashtags, visual prompt and a disclosure that the character is fictional.
5. This version creates **review briefs only**, not rendered MP4 videos. The creative direction is tasteful, non-explicit Malayali glamour/fashion/dance featuring fictional adults. A genuinely free video-generation API is not configured in the repository, so it does not claim to create finished cinematic clips.

## Before Instagram publishing can be enabled

The Instagram account details can be supplied later; do not put passwords or access tokens into chat or source code. For publishing, configure Meta's official Instagram Graph API with:
- A public Instagram Professional (Creator or Business) account.
- The required Meta app, permissions and connected Facebook Page.
- A secure, reachable HTTPS media-hosting location for approved videos (GitHub Actions artifacts are private review files and are not a supported permanent media URL for Instagram publishing).
- Repository secrets for Meta credentials, added only through **Settings → Secrets and variables → Actions**.

A future publishing workflow must require an explicit manual approval input and must publish only items marked approved. No automatic public publishing is enabled by this change.

## Cost and quality note

The current Gemini/Groq secrets generate text, not cinematic footage. Video generation requires a separate service or a locally hosted model. Do not add a paid provider or enable billing without an explicit decision. Free web-app credits cannot be assumed to be available to GitHub Actions.
