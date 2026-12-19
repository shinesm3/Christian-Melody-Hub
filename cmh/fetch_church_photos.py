"""Fetch and save exact licensed Commons photos for a church."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import church_photo as cp  # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: python cmh/fetch_church_photos.py <church-id> [bank.json]")
    church_id = sys.argv[1]
    bank_path = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "kerala_churches.json"
    data = json.loads(bank_path.read_text(encoding="utf-8"))
    churches = data["churches"] if isinstance(data, dict) else data
    church = next((c for c in churches if c["id"] == church_id), None)
    if church is None:
        sys.exit(f"Church id not found in {bank_path}: {church_id}")
    if cp.saved_photos(church):
        print(f"Photos for {church_id} are already saved; nothing to fetch.")
        return
    try:
        photos = cp.resolve_photos(church, save=True)
    except Exception as exc:
        print(f"FETCH FAILED: {exc}", flush=True)
        sys.exit(1)
    for p in photos:
        print(f"ok: {p['file']} | {p['license']} | {p['author']}")


if __name__ == "__main__":
    main()
