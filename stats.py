"""Reads the channel's public feed (no API key) and writes style_results.csv: views per art style.
views_48h is frozen the first time a video is at least 48 h old."""
import csv, json, os, re, datetime, requests
CH = os.getenv("CHANNEL_ID", "")


def main():
    if not CH:
        print("CHANNEL_ID not set, skipping stats"); return
    log = json.load(open("uploaded.json")) if os.path.exists("uploaded.json") else []
    xml = requests.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={CH}", timeout=30).text
    views = {}
    for m in re.finditer(r"<yt:videoId>(.*?)</yt:videoId>.*?<published>(.*?)</published>.*?views=\"(\d+)\"", xml, re.S):
        views[m.group(1)] = (m.group(2), int(m.group(3)))
    old = {}
    if os.path.exists("style_results.csv"):
        for r in csv.DictReader(open("style_results.csv")):
            old[r["video_id"]] = r
    now = datetime.datetime.now(datetime.timezone.utc)
    rows = []
    for x in log:
        vid = x["video_id"]
        pub, v = views.get(vid, (None, None))
        prev = old.get(vid, {})
        if v is None:
            v = int(prev.get("views_latest") or 0)
        age = 0.0
        if pub:
            age = (now - datetime.datetime.fromisoformat(pub)).total_seconds() / 3600
        v48 = prev.get("views_48h", "")
        if not v48 and age >= 48:
            v48 = v
        rows.append({"video_id": vid, "idea": x["idea"], "style": x.get("style", "photo_v1"), "published": pub or prev.get("published", ""),
                     "views_latest": v, "views_48h": v48, "checked_at": now.strftime("%Y-%m-%d %H:%M")})
    with open("style_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["video_id", "idea", "style", "published", "views_latest", "views_48h", "checked_at"])
        w.writeheader(); w.writerows(rows)
    done = [r for r in rows if r["views_48h"] != ""]
    print("videos:", len(rows), "with 48h data:", len(done))

if __name__ == "__main__":
    main()

