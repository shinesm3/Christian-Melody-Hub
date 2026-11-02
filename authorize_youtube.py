"""Run locally once to authorize the Popcorn Mollywood YouTube channel."""
import pickle
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
CLIENT_SECRET_FILE = "client_secret.json"
TOKEN_FILE = "token.pickle"

if not Path(CLIENT_SECRET_FILE).exists():
    raise SystemExit("Download your OAuth Desktop app JSON and save it as client_secret.json first.")

print("IMPORTANT: In the browser window, sign in to the Google account that manages Popcorn Mollywood.")
flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET_FILE, SCOPES)
credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")

youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
response = youtube.channels().list(part="id,snippet", mine=True, maxResults=50).execute()
channels = response.get("items", [])
if not channels:
    raise SystemExit("No YouTube channel was returned. Check the Google account and channel permissions.")
if len(channels) != 1:
    raise SystemExit(
        "More than one channel was returned. For safety, authorize using a Google login "
        "that resolves to Popcorn Mollywood only; this prevents uploading to the wrong channel."
    )

print("\nChannels returned by this OAuth login:")
for channel in channels:
    print(f"Channel name: {channel['snippet']['title']}\nChannel ID:   {channel['id']}\n")

with open(TOKEN_FILE, "wb") as handle:
    pickle.dump(credentials, handle)
print("Saved token.pickle. Do not upload this file to GitHub as a normal repository file.")
print("Use it only to create the TOKEN_PICKLE_B64 GitHub Actions secret.")