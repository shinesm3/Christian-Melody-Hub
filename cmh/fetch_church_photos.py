"""Fetch licensed Commons photographs once on a local PC and commit them with the project.

Usage: python cmh\\fetch_church_photos.py st-francis-fort-kochi
"""
import json
import sys
from io import BytesIO
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import church_photo as cp  # noqa: E402


def load_church(church_id, bank_path):
    data = json.loads(Path(bank_path).read_text(encoding="utf-8"))
    churches = data["churches"] if isinstance(data, dict) else data
    for church in churches:
        if church["id"] == church_id:
            return church
    sys.exit(f"Church id not found in {bank_path}: {church_id}")


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: python cmh\\fetch_church_photos.py <church-id> [bank.json]")
    church_id = sys.argv[1]
    bank = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "kerala_churches.json"
    church = load_church(church_id, bank)
    folder = cp.LOCAL_DIR / church_id
    folder.mkdir(parents=True, exist_ok=True)
    kept = []
    for n, entry in enumerate(church.get("photos", []), start=1):
        if "commons" not in entry:
            continue
        try:
            info = cp.commons_info(entry["commons"])
            if info["mime"] not in ("image/jpeg", "image/png"):
                raise RuntimeError(f"not JPEG/PNG ({info['mime']})")
            if max(info["width"], info["height"]) < cp.MIN_LONG_SIDE:
                raise RuntimeError(f"too small ({info['width']}x{info['height']})")
            if not cp.allowed_license(info["license"]):
                raise RuntimeError(f"licence not allowed: {info['license'] or 'unknown'}")
            response = cp._get(info["url"])
            image = Image.open(BytesIO(response.content))
            image.verify()
            suffix = ".png" if image.format == "PNG" else ".jpg"
            name = f"photo_{n}{suffix}"
            (folder / name).write_bytes(response.content)
            kept.append({
                "file_name": name, "file": info["title"], "author": info["author"],
                "license": info["license"], "source": info["page"],
                "credit": f"{info['author']} / {info['license']} / Wikimedia Commons"
            })
            print(f"Saved {name}: {info['title']} ({info['license']}, {info['author']})", flush=True)
        except Exception as exc:
            print(f"Skipped {entry['commons']}: {exc}", flush=True)
    if not kept:
        sys.exit("No photo could be saved. Add another eligible Commons file or provide your own permitted photo.")
    sidecar = folder / "credits.json"
    sidecar.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(f"Done. Commit cmh/church_photos/{church_id}/ including the image(s) and credits.json.", flush=True)


if __name__ == "__main__":
    main()
