"""Create (or reuse) a GitHub release and upload release assets, streaming large files.

The token is read from the GITHUB_TOKEN / GITHUB_PERSONAL_ACCESS_TOKEN environment variable
(on Windows also from the user-scope variable) and is never printed.

    python tools/publish_release.py --repo owner/name --tag v1.0.0 --title "GubiAI Open 1.0" \
        --notes-file dist/NOTES.md dist/gubiai-voices-v1.zip dist/gubiai-open-4b-Q3_K_M.gguf
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def token() -> str:
    for name in ("GITHUB_TOKEN", "GITHUB_PERSONAL_ACCESS_TOKEN"):
        if os.environ.get(name):
            return os.environ[name]
    if os.name == "nt":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            for name in ("GITHUB_TOKEN", "GITHUB_PERSONAL_ACCESS_TOKEN"):
                try:
                    return winreg.QueryValueEx(k, name)[0]
                except OSError:
                    pass
    raise SystemExit("no GitHub token in GITHUB_TOKEN / GITHUB_PERSONAL_ACCESS_TOKEN")


def api(method: str, url: str, tok: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "gubiai-open-release",
        **({"Content-Type": "application/json"} if data else {}),
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def upload(upload_url: str, path: Path, tok: str) -> dict:
    base = upload_url.split("{")[0]
    u = urllib.parse.urlparse(base + "?" + urllib.parse.urlencode({"name": path.name}))
    size = path.stat().st_size
    conn = http.client.HTTPSConnection(u.netloc, timeout=600)
    conn.putrequest("POST", f"{u.path}?{u.query}")
    for k, v in {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/octet-stream", "Content-Length": str(size),
                 "User-Agent": "gubiai-open-release"}.items():
        conn.putheader(k, v)
    conn.endheaders()
    sent, t0, last = 0, time.time(), 0.0
    with path.open("rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            conn.send(chunk)
            sent += len(chunk)
            if time.time() - last > 15:
                last = time.time()
                rate = sent / max(time.time() - t0, 1e-3) / 1e6
                print(f"   {path.name}: {sent / size:5.1%} ({rate:.1f} MB/s)", flush=True)
    resp = conn.getresponse()
    out = resp.read()
    if resp.status >= 300:
        raise SystemExit(f"upload failed {resp.status}: {out[:300]!r}")
    return json.loads(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--notes-file", type=Path, default=None)
    p.add_argument("--target", default="main")
    p.add_argument("--replace", action="store_true", help="delete assets with the same name first")
    p.add_argument("--draft", action="store_true", help="create/keep the release as a draft")
    p.add_argument("files", nargs="*", type=Path)
    a = p.parse_args(argv)

    tok = token()
    base = f"https://api.github.com/repos/{a.repo}"
    notes = a.notes_file.read_text(encoding="utf-8") if a.notes_file else ""
    # drafts are not found by /releases/tags/<tag>, so look through the list
    found = [r for r in api("GET", f"{base}/releases?per_page=100", tok) if r.get("tag_name") == a.tag]
    if found:
        rel = api("PATCH", f"{base}/releases/{found[0]['id']}", tok, {"name": a.title, "body": notes, "draft": a.draft})
        print("release exists:", rel["html_url"])
    else:
        rel = api("POST", f"{base}/releases", tok, {"tag_name": a.tag, "target_commitish": a.target,
                                                    "name": a.title, "body": notes, "draft": a.draft})
        print("release created:", rel["html_url"])
    existing = {x["name"]: x for x in rel.get("assets", [])}
    for f in a.files:
        if f.name in existing:
            if not a.replace and existing[f.name]["size"] == f.stat().st_size:
                print("   skip (already uploaded):", f.name)
                continue
            api("DELETE", f"{base}/releases/assets/{existing[f.name]['id']}", tok)
        print("uploading", f.name, f"{f.stat().st_size / 1e6:.1f} MB", flush=True)
        asset = upload(rel["upload_url"], f, tok)
        print("   done:", asset["browser_download_url"], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
