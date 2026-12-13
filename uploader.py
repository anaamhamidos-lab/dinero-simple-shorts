"""YouTube Data API v3 upload with OAuth refresh token."""
import os, time, socket
socket.setdefaulttimeout(300)  # no upload may hang longer than 5 min
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


GUIDE_URL = "https://adsnow.gumroad.com/l/7-income-streams-guide?utm_source=youtube_dinero"  # last line before the hashtags, never the first line


def service():
    creds = Credentials(None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YOUTUBE_CLIENT_ID"], client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(video, thumb, meta, privacy=None, shorts=True):
    privacy = privacy or os.getenv("PRIVACY", "private")
    yt = service()
    title = meta["title"][:90]
    if shorts and "#shorts" not in title.lower():
        title = (title[:80] + " #shorts").strip()
    if shorts:
        tags = list(dict.fromkeys(meta.get("tags", []) + ["finanzas personales", "ahorro", "dinero", "habitos de dinero", "educacion financiera", "shorts"]))
        desc = (f"{meta['description_line']}\n\nSigue el canal para m\u00e1s h\u00e1bitos de dinero simples.\n\n"
                "#dinero #finanzaspersonales #ahorro #habitosdedinero #shorts")
    else:
        tags = list(dict.fromkeys(meta.get("tags", []) + ["finanzas personales", "ahorro", "dinero", "habitos de dinero", "educacion financiera"]))
        desc = (f"{meta['description_line']}\n\nSigue el canal para m\u00e1s h\u00e1bitos de dinero simples.\n\n"
                "#dinero #finanzaspersonales #ahorro #habitosdedinero")
    desc = desc.replace("\n\n#dinero", "\n\nContenido educativo, no es asesoria financiera.\n\n#dinero", 1)
    # guide link goes last, just above the hashtags: the description opens with the video's own line and its sources
    desc = desc.replace("\n\n#dinero", "\n\nGuía en inglés:\n" + GUIDE_URL + "\n\n#dinero", 1)
    body = {"snippet": {"title": title, "description": desc, "tags": tags, "categoryId": "27",
                        "defaultLanguage": "es", "defaultAudioLanguage": "es"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    print("upload: starting resumable insert", flush=True)
    def _insert(b):
        r = yt.videos().insert(part="snippet,status", body=b,
                               media_body=MediaFileUpload(video, mimetype="video/mp4", resumable=True, chunksize=-1))
        rp = None
        while rp is None:
            _, rp = r.next_chunk()
        return rp
    try:
        resp = _insert(body)
    except Exception as e:
        if "containsSyntheticMedia" in str(e) or "Unknown" in str(e):
            print("containsSyntheticMedia rejected, retrying without it:", str(e)[:200])
            body["status"].pop("containsSyntheticMedia", None)
            resp = _insert(body)
        else:
            raise
    vid = resp["id"]
    print("upload: done", vid, flush=True)
    try:
        import json as _json, datetime as _dt
        _json.dump({"video_id": vid, "title": title, "description": desc, "tags": tags,
                    "url": f"https://youtube.com/shorts/{vid}",
                    "published_at": _dt.datetime.utcnow().isoformat()},
                   open("caption.json", "w"), indent=2)
    except Exception as e:
        print("caption.json skipped:", e)
    try:  # custom thumbnails need a verified channel; Shorts mostly ignore them, so best effort
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumb)).execute()
    except Exception as e:
        print("thumbnail skipped:", e)
    return vid







