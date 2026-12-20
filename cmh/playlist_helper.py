"""Add a freshly uploaded video to a channel playlist, found by a word in its title.

Never raises: a playlist problem must not fail a day's upload. Needs the full YouTube scope on
CMH_YOUTUBE_REFRESH_TOKEN (upload-only tokens get 403 and only a warning is printed).
"""
import os

PLAYLIST_FOR = {
    "church": "Kerala Church Stories",
    "blessing": "Morning Blessing",
    "prayer": "Night Prayer",
    "mystery": "Bible Quiz Stories",
    "christmas": "Christmas",
}


def _client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=os.environ["CMH_YOUTUBE_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],
                        client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def add_to_playlist(video_id, series, yt=None):
    """series: one of PLAYLIST_FOR keys. Returns True when added."""
    name = PLAYLIST_FOR.get(series, series)
    try:
        yt = yt or _client()
        token, playlist_id = None, None
        while not playlist_id:
            res = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=token).execute()
            for p in res.get("items", []):
                if name.lower() in p["snippet"]["title"].lower():
                    playlist_id = p["id"]
                    break
            token = res.get("nextPageToken")
            if not token:
                break
        if not playlist_id:
            print(f"::warning::No playlist with '{name}' in its title; video not added.", flush=True)
            return False
        yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": playlist_id, "position": 0,
            "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
        print(f"Added https://youtu.be/{video_id} to playlist '{name}'.", flush=True)
        return True
    except Exception as exc:
        print(f"::warning::Could not add {video_id} to playlist '{name}': {exc}", flush=True)
        return False
