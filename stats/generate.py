#!/usr/bin/env python3
"""Refresh app-stats.json from GitHub release asset download counts.

stats/baseline.json holds the download_count of every asset at the moment the
counter was zeroed. Every run reports only the growth since then, so the numbers
stop including test installs from before the baseline.
"""
import collections
import datetime
import json
import os
import urllib.request

REPO = os.environ.get("STATS_REPO", "ysedeq/noor-alhuda")
HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(HERE, "baseline.json")
OUT = os.path.join(HERE, "app-stats.json")


def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "app-stats"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def releases():
    page = 1
    while True:
        batch = api(f"releases?per_page=100&page={page}")
        if not batch:
            return
        yield from batch
        page += 1


def track(name):
    if name.startswith("ibtihal_"):
        return "ibtihal"
    if name.startswith("muslim-v") or name.startswith("noor-al-islam-2-"):
        return "muslim"
    return "noor"


def version(name):
    for prefix in ("quran-app-v", "noor-al-islam-2-v", "noor-al-islam-", "muslim-v"):
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    for suffix in (".apk", ".mp3"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return name


def main():
    with open(BASELINE, encoding="utf-8") as handle:
        baseline = json.load(handle)
    before = baseline["assets"]

    assets = []
    for release in releases():
        for asset in release.get("assets", []):
            assets.append({
                "name": asset["name"],
                "date": release.get("published_at") or release.get("created_at") or "",
                "count": asset.get("download_count", 0),
            })

    deltas = []
    for asset in assets:
        deltas.append({
            **asset,
            "track": track(asset["name"]),
            "version": version(asset["name"]),
            "delta": asset["count"] - before.get(asset["name"], 0),
        })

    by_version = collections.Counter()
    by_track = collections.Counter()
    for row in deltas:
        by_version[row["version"]] += row["delta"]
        by_track[row["track"]] += row["delta"]

    versions = [{"version": v, "count": c} for v, c in sorted(by_version.items(), key=lambda kv: (-kv[1], kv[0])) if c > 0]
    if not versions and deltas:
        # Nothing has moved since the baseline yet; show the newest build at zero
        # so the screen always has a row.
        newest = max(deltas, key=lambda row: row["date"])
        versions = [{"version": newest["version"], "count": 0}]

    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    stats = {
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "baseline_at": baseline["created_at"],
        "downloads": {
            "total_since_baseline": sum(by_track.values()),
            "by_version": versions,
            "by_track": [{"track": t, "count": by_track.get(t, 0)} for t in ("noor", "muslim", "ibtihal")],
        },
        "usage": {
            # All zero until the GA4 events ship: the app has gtag code but no
            # measurement id wired in, so nothing reaches G-VQCBB2ZV3P yet.
            "active_devices_7d": 0,
            "opens_7d": 0,
            "top_surahs": [],
            "surah_downloads": 0,
            "status": "pending_ga_events",
        },
    }

    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(stats, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"{stats['generated_at']}: {stats['downloads']['total_since_baseline']} downloads since {stats['baseline_at']}")


if __name__ == "__main__":
    main()
