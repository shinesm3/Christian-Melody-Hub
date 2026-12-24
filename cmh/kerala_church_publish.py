"""Production runner for the isolated Kerala Church Stories series.

Uploads one curated church episode at a time. It stages as unlisted, records the
YouTube video ID in repository state, and only then changes visibility to public.
A pending upload is finalized before any new episode is rendered.
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parents[1]
CMH = ROOT / "cmh"
BANK = CMH / "kerala_churches.json"
STATE = CMH / "kerala_church_state.json"
OUTPUT = ROOT / "work_kerala_church" / "kerala_church_story_preview.mp4"
REPORT = ROOT / "work_kerala_church" / "review_packet.json"


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def youtube():
    required = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET",
                "CMH_YOUTUBE_REFRESH_TOKEN", "CMH_YOUTUBE_CHANNEL_ID")
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        raise RuntimeError("Missing GitHub Actions secrets/variable: " + ", ".join(missing))
    credentials = Credentials(
        None, refresh_token=os.environ["CMH_YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"])
    service = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    expected = os.environ["CMH_YOUTUBE_CHANNEL_ID"].strip()
    actual = [x["id"] for x in service.channels().list(part="id", mine=True).execute().get("items", [])]
    if expected not in actual:
        raise RuntimeError("YouTube OAuth token does not belong to the configured channel.")
    return service


def select_next(bank, state):
    used = set(state.get("uploaded_church_ids", []))
    photo_root = CMH / "church_photos"
    for church in bank["churches"]:
        if church["id"] in used or church.get("approved", True) is False:
            continue
        has_saved = (photo_root / church["id"] / "credits.json").is_file()
        has_candidates = bool(church.get("photos"))
        if has_saved or has_candidates:
            return church
    raise RuntimeError(
        "No unused curated church with a real-photo source remains. Add researched church records "
        "and verified, licensed exact-church photographs before the next scheduled publication. "
        "No repeat will be made."
    )


def make_description(church, report):
    lines = [
        f"{church['name']} | {church['location']}, {church['district']}",
        "",
        "കേരളത്തിലെ പൈതൃക ദേവാലയങ്ങളുടെ ചരിത്രവും വിശേഷങ്ങളും മലയാളത്തിൽ.",
        "",
        "Sources:",
    ]
    lines.extend(f"- {s['title']}: {s['url']}" for s in church.get("sources", []))
    lines += ["", "Photograph credits:"]
    for item in report.get("church_photos", []):
        lines.append(f"- {item.get('attribution', 'Photograph attribution unavailable')} | "
                     f"{item.get('source', '')} | {item.get('license', '')}")
    lines += ["", "#Shorts #KeralaChurchHistory #MalayalamChristian #ChristianMelodyHub"]
    return "\n".join(lines)


def publish_pending(yt, state):
    pending = state.get("pending_public")
    if not pending:
        return False
    episode = state.setdefault("episodes", {}).setdefault(pending["church_id"], {})
    try:
        yt.videos().update(
            part="status",
            body={"id": pending["video_id"], "status": {"privacyStatus": "public"}}
        ).execute()
        episode["visibility"] = "public"
    except Exception as exc:  # the YouTube token may only allow uploads (no privacy changes)
        print(f"::warning::Could not change https://youtu.be/{pending['video_id']} to public ({exc}). "
              "Make it public by hand in YouTube Studio. It is recorded as used, so it will not repeat.", flush=True)
        episode["visibility"] = "unlisted_make_public_by_hand"
        state["uploaded_church_ids"] = sorted(set(state.get("uploaded_church_ids", [])) | {pending["church_id"]})
        state["pending_public"] = None
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return "recorded"
    episode["published_at_utc"] = datetime.now(timezone.utc).isoformat()
    state["uploaded_church_ids"] = sorted(set(state.get("uploaded_church_ids", [])) | {pending["church_id"]})
    state["last_published"] = {"church_id": pending["church_id"], "video_id": pending["video_id"],
                               "url": "https://youtu.be/" + pending["video_id"],
                               "published_at_utc": episode["published_at_utc"]}
    state["pending_public"] = None
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PUBLIC: https://youtu.be/" + pending["video_id"], flush=True)
    return True


def stage_one(yt, bank, state, privacy="unlisted"):
    import kerala_church_story as renderer
    church = select_next(bank, state)
    print(f"Selected unused church: {church['id']} — {church['name']}", flush=True)
    renderer.render_preview(church["id"])
    if not OUTPUT.is_file() or OUTPUT.stat().st_size < 100_000:
        raise RuntimeError("Rendered MP4 is missing or unexpectedly small.")
    report = read_json(REPORT, {})
    if report.get("church_id") != church["id"]:
        raise RuntimeError("Review packet church ID does not match selected church.")
    import re
    story_title = " ".join(str(report.get("title_ml", "")).split())
    if not re.fullmatch(r"[\u0d00-\u0d7fA-Za-z0-9\s.,:;!?\-\u2013'\"()|/&]+", story_title) or not re.search(r"[\u0d00-\u0d7f]", story_title):
        story_title = church["name"]
    title = f"{story_title} | {church['name']} #Shorts"
    title = title[:100]
    body = {
        "snippet": {"title": title, "description": make_description(church, report),
                    "tags": ["Kerala Church History", "Malayalam Christian", "Church Stories",
                             "Christian Melody Hub", "Shorts"], "categoryId": "22"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True}
    }
    # Rendering takes ~40 minutes, so the connection opened at login has gone stale by now.
    # Open a fresh YouTube connection for the upload and retry if the network drops.
    import time
    result = None
    for attempt in range(1, 4):
        try:
            yt = youtube()
            result = yt.videos().insert(
                part="snippet,status", body=body,
                media_body=MediaFileUpload(str(OUTPUT), mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024)
            ).execute(num_retries=3)
            break
        except (BrokenPipeError, ConnectionError, OSError) as exc:
            print(f"Upload connection problem (attempt {attempt}/3): {exc}", flush=True)
            if attempt == 3:
                raise
            time.sleep(20 * attempt)
    video_id = result.get("id")
    if not video_id:
        raise RuntimeError("YouTube did not return a video ID; state was not advanced.")
    import playlist_helper
    playlist_helper.add_to_playlist(video_id, "church", yt)
    now = datetime.now(timezone.utc).isoformat()
    episode = {"video_id": video_id, "url": "https://youtu.be/" + video_id, "staged_at_utc": now, "title": title}
    if privacy == "public":
        episode.update(visibility="public", published_at_utc=now)
        state["uploaded_church_ids"] = sorted(set(state.get("uploaded_church_ids", [])) | {church["id"]})
        state["last_published"] = {"church_id": church["id"], "video_id": video_id,
                                   "url": "https://youtu.be/" + video_id, "published_at_utc": now}
        state["pending_public"] = None
    else:
        episode["visibility"] = "pending_public"
        state["pending_public"] = {"church_id": church["id"], "video_id": video_id}
    state.setdefault("episodes", {})[church["id"]] = episode
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"UPLOADED {privacy.upper()}: https://youtu.be/{video_id}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage-next", action="store_true")
    parser.add_argument("--publish-pending", action="store_true")
    parser.add_argument("--privacy", choices=["public", "unlisted"], default="unlisted")
    parser.add_argument("--next-id", action="store_true", help="print the next unused church id and exit (no YouTube login)")
    args = parser.parse_args()
    if args.next_id:
        st = read_json(STATE, {"uploaded_church_ids": []})
        if st.get("pending_public"):
            print(st["pending_public"]["church_id"])
        else:
            print(select_next(read_json(BANK, {}), st)["id"])
        return
    if args.stage_next == args.publish_pending:
        parser.error("Choose exactly one of --stage-next or --publish-pending.")
    state = read_json(STATE, {"uploaded_church_ids": [], "episodes": {}, "pending_public": None})
    yt = youtube()
    if args.publish_pending:
        if not publish_pending(yt, state):
            print("No pending video to publish.", flush=True)
        return
    if state.get("pending_public"):
        if publish_pending(yt, state) is True:
            print("Existing staged episode published; no second episode created in this run.", flush=True)
            return
    bank = read_json(BANK, {})
    stage_one(yt, bank, state, args.privacy)


if __name__ == "__main__":
    main()
