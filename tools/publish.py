"""Publish one post folder to Instagram through the official Graph API.

  python3 tools/publish.py posts/2026-12-25-puzzle            # check only, posts nothing
  python3 tools/publish.py posts/2026-12-25-puzzle --publish  # really posts

The folder holds 01.jpg, 02.jpg, ... (2 to 10 JPEGs) and caption.txt, already
pushed to the main branch. The token is read from IG_ACCESS_TOKEN and is never
printed. A post that went out leaves published.json, which blocks a second run.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = "https://raw.githubusercontent.com/dlckdgns505-ui/eduplaylab-instagram/main/"
API = "https://graph.facebook.com/v27.0/"
ACCOUNT = "eduplaylab.epl"


def call(path, data=None, **query):
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body)
    req.add_header("Authorization", "Bearer " + os.environ["IG_ACCESS_TOKEN"])
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Meta API error {e.code} on {path}: {e.read().decode(errors='replace')}")


def wait_ready(container):
    for _ in range(30):
        status = call(container, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            sys.exit(f"Container {container} failed: {status}. Nothing was posted.")
        time.sleep(4)
    sys.exit(f"Container {container} was not ready in time. Nothing was posted.")


def main():
    args = [a for a in sys.argv[1:] if a != "--publish"]
    if len(args) != 1:
        sys.exit(__doc__)
    folder = (ROOT / args[0]).resolve()
    rel = folder.relative_to(ROOT).as_posix()
    if (folder / "published.json").exists():
        sys.exit(f"{rel} was already published. Stopping.")

    images = sorted(folder.glob("[0-9][0-9].jpg"))
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    if not 2 <= len(images) <= 10:
        sys.exit(f"Need 2 to 10 images, found {len(images)}.")
    if len(caption) > 2200:
        sys.exit("Caption is longer than 2200 characters.")

    urls = [RAW + urllib.parse.quote(f"{rel}/{p.name}") for p in images]
    for path, url in zip(images, urls):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                same = r.read() == path.read_bytes()
        except urllib.error.HTTPError as e:
            sys.exit(f"{url} is not public yet ({e.code}). Push to main first.")
        if not same:
            sys.exit(f"{url} differs from the local file. Push to main and wait a few minutes.")

    accounts = call("me/assigned_instagram_accounts", fields="id,username")["data"]
    ig = next((a["id"] for a in accounts if a["username"] == ACCOUNT), None)
    if not ig:
        sys.exit(f"The token has no access to @{ACCOUNT}.")

    print(f"Account: @{ACCOUNT}\nImages: {len(images)}\nCaption:\n{caption}\n")
    if "--publish" not in sys.argv:
        print("Check passed. Nothing was posted.")
        return

    children = [call(f"{ig}/media", {"image_url": u, "is_carousel_item": "true"})["id"] for u in urls]
    for c in children:
        wait_ready(c)
    post = call(f"{ig}/media", {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption})["id"]
    wait_ready(post)
    media = call(f"{ig}/media_publish", {"creation_id": post})["id"]
    # Written before the permalink lookup, so a failure there cannot allow a double post.
    record = {"media_id": media}
    (folder / "published.json").write_text(json.dumps(record) + "\n", encoding="utf-8")
    record["permalink"] = call(media, fields="permalink").get("permalink")
    (folder / "published.json").write_text(json.dumps(record) + "\n", encoding="utf-8")
    print("Published:", record["permalink"])


if __name__ == "__main__":
    main()
