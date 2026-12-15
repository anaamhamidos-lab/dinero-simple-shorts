"""Builds a 1080x1920 Short with ffmpeg: stock clips (Pexels) or Pillow fallback, word-by-word captions,
hook text, progress bar, watermark, synthesized royalty-free music + whoosh."""
import os, re, random, subprocess, time, unicodedata, requests
from voice import duration

W, H = 1080, 1920
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def run(cmd):
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=420)
        return
    except subprocess.TimeoutExpired:
        print("::warning::ffmpeg hit the 420s limit, retrying once with a faster preset and a 600s limit", flush=True)
    cmd2 = list(cmd)
    if "-preset" in cmd2 and "libx264" in cmd2:
        cmd2[cmd2.index("-preset") + 1] = "ultrafast"
    subprocess.run(cmd2, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600)


def pexels_clips(queries, need, workdir):
    key = os.getenv("PEXELS_API_KEY")
    if not key:
        return []
    got = []
    random.shuffle(queries)
    for q in queries:
        if len(got) >= need:
            break
        try:
            r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key},
                             params={"query": q, "orientation": "portrait", "per_page": 8}, timeout=30)
            vids = r.json().get("videos", [])
            random.shuffle(vids)
            for v in vids[:2]:
                files = [f for f in v["video_files"] if f.get("width") and 700 <= f["width"] <= 1300]
                if not files:
                    continue
                f = sorted(files, key=lambda x: x["width"])[-1]
                p = os.path.join(workdir, f"src{len(got)}.mp4")
                open(p, "wb").write(requests.get(f["link"], timeout=120).content)
                got.append(p)
                if len(got) >= need:
                    break
        except Exception as e:
            print("pexels error:", q, e)
    return got


def mixkit_clips(queries, need, workdir):
    """Keyless license-free stock clips from mixkit.co. Scrapes search/category pages for titled candidates."""
    import urllib.parse
    BAD = ("crypto", "bitcoin", "casino", "forex", "stock-market", "gambling", "trading", "poker")
    got, seen = [], set()
    KW = ("money", "cash", "coin", "dollar", "peso", "bill", "bank", "budget", "saving", "wallet",
          "price", "shopping", "shop", "store", "market", "card", "credit", "debt", "salary", "pay",
          "financ", "account", "calculator", "expense", "income", "jar", "buy", "sell", "supermarket",
          "receipt", "loan", "rich", "poor", "spend", "cost", "euro")
    # Topical tag pages built from this video's own queries (Mixkit ignores ?q=; unknown tags return nothing).
    # NO generic category fallback: unrelated footage is never used (user rule: footage must match the topic).
    pages, tried = [], set()
    for q in queries:
        q = (q or "").strip().lower()
        if not q:
            continue
        ws = [w for w in re.split(r"[^a-z]+", q) if w]
        for sl in ["-".join(ws)] + [w for w in ws if len(w) >= 4]:
            if sl and sl not in tried:
                tried.add(sl)
                pages.append((f"https://mixkit.co/free-stock-video/{sl}/", False))
    import random as _r
    _fin = ['money', 'cash', 'calculator', 'coins', 'credit-card', 'wallet', 'shopping', 'bank', 'supermarket']
    _r.shuffle(_fin)
    pages = [('https://mixkit.co/free-stock-video/' + s + '/', True) for s in _fin[:4]] + pages
    for url, is_search in pages:
        if len(got) >= need:
            break
        html = None
        for attempt in range(3):
            try:
                html = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}, timeout=25).text
                if "free-stock-video" in html:
                    break
                print("mixkit page suspicious (no video links), retrying:", url, flush=True)
                html = None
            except Exception as e:
                print("mixkit page error:", url, e, flush=True)
            time.sleep(8)
        if html is None:
            continue
        cands = []
        for m in re.finditer(r'href="/free-stock-video/([a-z0-9-]+)-(\d+)/"', html):
            title, vid = m.group(1), m.group(2)
            if vid in seen or any(b in title for b in BAD):
                continue
            if is_search and not any(k in title for k in KW):
                continue
            seen.add(vid)
            cands.append((title, vid))
        random.shuffle(cands)
        for title, vid in cands:
            if len(got) >= need:
                break
            for res in ("720", "360"):
                ok = False
                for attempt in range(2):
                    try:
                        r = requests.get(f"https://assets.mixkit.co/videos/{vid}/{vid}-{res}.mp4", timeout=90)
                        if r.ok and len(r.content) > 500000:
                            p = os.path.join(workdir, f"mk{len(got)}.mp4")
                            open(p, "wb").write(r.content)
                            got.append(p)
                            print(f"mixkit clip: {title} ({res})", flush=True)
                            ok = True
                            break
                    except Exception as e:
                        print("mixkit dl error:", vid, res, e, flush=True)
                        time.sleep(5)
                if ok:
                    break
    return got


def ai_images(queries, n, workdir, style=None):
    """Keyless AI images (pollinations.ai). Returns whatever downloaded OK."""
    import urllib.parse
    out = []
    for i, q in enumerate((queries * 3)[:n]):
        look = (style or {}).get("prompt") or "cinematic photograph, dramatic rim lighting, shallow depth of field, teal and orange grade"
        prompt = (f"{q}, {look}, emotional and expressive, evocative scene, ultra detailed, consistent style, 9:16 vertical composition, "
                  "main subject in the upper-middle of the frame, calm empty space in the lower third, no text, no letters, no logos")
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) +
               f"?width=1080&height=1920&model=flux&enhance=true&nologo=true&seed={random.randint(1, 10**6)}")
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=120)
                if r.ok and r.headers.get("content-type", "").startswith("image"):
                    p = os.path.join(workdir, f"ai{i}.jpg")
                    open(p, "wb").write(r.content)
                    out.append(p)
                    time.sleep(46)  # free tier: 1 image per 45 s per IP
                    break
                print("ai image status", r.status_code)
                time.sleep(46)
            except Exception as e:
                print("ai image failed:", e)
                time.sleep(10)
    return out


def make_segments(clips, images, total, workdir):
    segs = []
    n = 5
    seg_len = total / n  # exact, so the loop tail that follows is never trimmed away
    # the last shot reuses the opening clip, so the final frame flows back into frame 1
    # and a rewatch loops cleanly
    order = [0, 1, 2, 3, 0] if len(clips) >= 4 else [i % len(clips) for i in range(n - 1)] + [0]
    for i in range(n):
        out = os.path.join(workdir, f"seg{i}.mp4")
        if clips:
            c = clips[order[i] % len(clips)]
            vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},eq=brightness=-0.08:saturation=0.85,fps=30,tpad=stop_mode=clone:stop_duration=30"
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", c, "-t", f"{seg_len:.2f}",
                 "-vf", vf, "-an", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", out])
        else:
            im = images[i % len(images)]
            frames = int(seg_len * 30)
            if i % 2 == 0:
                z = "min(zoom+0.00045,1.22)"
            else:
                z = "if(eq(on,1),1.20,max(zoom-0.00045,1.0))"
            vf = (f"crop=iw:ih*0.94:0:0,scale=2160:3840:flags=lanczos,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=30,fade=t=in:st=0:d=0.25,format=yuv420p")
            run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", im, "-vf", vf,
                 "-frames:v", str(frames), "-c:v", "libx264", "-preset", "ultrafast", out])
        segs.append(out)
    return segs


def ass_time(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(timings, path, badges=None):
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            "Style: Main,DejaVu Sans,78,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,1,0,1,8,3,2,90,150,520,1\n"
            "Style: Hi,DejaVu Sans,78,&H0000E0FF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,1,0,1,8,3,2,90,150,520,1\n"
            "Style: Badge,DejaVu Sans,150,&H0000E0FF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,1,0,1,10,4,9,0,60,140,1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    # group words into short phrases (3-4 words, break after punctuation)
    chunks, cur = [], []
    for w in timings:
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.,?!:;]$", w["w"]):
            if len(cur) >= 2 or re.search(r"[.?!]$", w["w"]):
                chunks.append(cur); cur = []
    if cur:
        chunks.append(cur)
    lines = []
    for i, c in enumerate(chunks):
        s = c[0]["s"]
        e = chunks[i + 1][0]["s"] if i + 1 < len(chunks) else c[-1]["e"] + 0.3
        txt = " ".join(x["w"] for x in c).replace("{", "").replace("}", "")
        fade = "{\\fad(60,0)\\fscx92\\fscy92\\t(0,110,\\fscx100\\fscy100)}"
        lines.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Main,,0,0,0,,{fade}{txt}")
    # numbered step badges: one big digit on screen for the length of each step
    for n, (bs, be) in enumerate((badges or []), start=1):
        if be > bs:
            lines.append(f"Dialogue: 1,{ass_time(bs)},{ass_time(be)},Badge,,0,0,0,,{n}")
    open(path, "w").write(head + "\n".join(lines) + "\n")


def _norm_word(w):
    w = unicodedata.normalize("NFD", (w or "").lower())
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"[^0-9a-z]+", "", w)


def _step_texts(script):
    """The three spoken steps: the bank's points when present, else the body split into its
    sentences (the LLM path returns no points). Objections are not needed: a badge runs from
    its step's first word to the next step's first word."""
    pts = [str(p).strip() for p in (script.get("points") or []) if str(p).strip()]
    if pts:
        return pts
    body = str(script.get("body") or "").strip()
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if s.strip()]
    return parts if len(parts) == 3 else []


def _find_seq(words, toks, start):
    n = len(toks)
    for i in range(start, len(words)):
        if words[i] != toks[0]:
            continue
        if n == 1 or (i + 1 < len(words) and words[i + 1] == toks[1]):
            return i
    return None


def step_badges(script, timings):
    """Times for a 1/2/3 badge per numbered step: start at the step's first spoken word,
    end where the next step starts (last one ends with the final spoken word)."""
    steps = _step_texts(script)
    if not steps or not timings:
        return []
    words = [_norm_word(t.get("w", "")) for t in timings]
    starts, idx, misses = [], 0, []
    for s in steps:
        toks = [t for t in (_norm_word(x) for x in s.split()) if t]
        j = None
        for lead in range(min(4, len(toks))):
            cand = toks[lead:]
            if not cand:
                break
            j = _find_seq(words, cand[:2] if len(cand) > 1 else cand, idx)
            if j is not None:
                break
        if j is None:
            misses.append(s[:40])
            continue
        starts.append(j)
        idx = j + 1
    print("step badges: starts", starts, "misses", misses, flush=True)
    if len(starts) != len(steps):
        return []
    end = timings[-1].get("e", timings[-1].get("s", 0))
    out = []
    for i, j in enumerate(starts):
        bs = timings[j].get("s", 0)
        be = timings[starts[i + 1]].get("s", 0) if i + 1 < len(starts) else end
        out.append((bs, be))
    return out


def esc(s):
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")


def make(script: dict, timings: list, workdir="work", out="final.mp4", handle="@DineroSimple-l6h"):
    os.makedirs(workdir, exist_ok=True)
    voice_len = duration("voice.mp3")
    # 12-40 s band. The six-rule shape (hook, promise with a number, save prompt, three
    # steps each answering an objection, closing question) needs about 30 s; the old
    # 18 s ceiling would cut the closing line off mid-sentence. Speech is never cut:
    # a long read is tightened with atempo first, and the ceiling only guards a runaway.
    TOTAL_MIN, TOTAL_MAX, TAIL = 12.0, 40.0, 0.35
    if voice_len > TOTAL_MAX - TAIL:
        tempo = min(1.35, voice_len / (TOTAL_MAX - TAIL))   # tighten the read, never cut speech
    elif voice_len < TOTAL_MIN - TAIL:
        tempo = max(0.90, voice_len / (TOTAL_MIN - TAIL))   # a very short read gets a touch slower
    else:
        tempo = 1.0
    speech = voice_len / tempo
    total = min(TOTAL_MAX, max(TOTAL_MIN, speech + TAIL))
    print(f"duration: voice {voice_len:.2f}s tempo {tempo:.3f} speech {speech:.2f}s total {total:.2f}s", flush=True)
    queries = list(script.get("visual_queries") or ["money", "saving coins", "city street"])
    clips = pexels_clips(queries, 5, workdir) or mixkit_clips(queries, 5, workdir)
    def _ok(p):
        try:
            return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',p], text=True, timeout=30).strip()) > 0.5
        except Exception:
            return False
    clips = [c for c in clips if _ok(c)]
    if len(clips) < 3:
        raise SystemExit("FATAL: fewer than 3 on-topic clips; refusing unrelated footage (user rule: footage must match topic)")
    images = []
    if not clips:
        raise SystemExit("FATAL: no stock clips from Pexels or Mixkit; AI-image fallback is disabled by user directive (real stock footage only)")
    # loop: the last LOOP_TAIL seconds are the opening frames again, so the closing
    # image hands back to the first image and the video restarts without a seam
    LOOP_TAIL = 0.35
    body = max(total - LOOP_TAIL, 1.0)
    segs = make_segments(clips, images, body, workdir)
    # the loop tail is a freeze of the opening frame, so the last frame IS the first frame
    still = os.path.join(workdir, "loopframe.png")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", segs[0], "-frames:v", "1", still])
    tail = os.path.join(workdir, "loop.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", still, "-t", f"{LOOP_TAIL:.2f}", "-r", "30",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", tail])
    with open(os.path.join(workdir, "list.txt"), "w") as f:
        f.writelines(f"file '{os.path.abspath(s)}'\n" for s in segs + [tail])
    base = os.path.join(workdir, "base.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(workdir, "list.txt"),
         "-t", f"{total:.2f}", "-c", "copy", base])
    ass = os.path.join(workdir, "subs.ass")
    scaled = [{"w": w["w"], "s": w["s"] / tempo, "e": w["e"] / tempo} for w in timings]
    _badges = step_badges(script, scaled)
    print("step badges:", [(round(a, 2), round(c, 2)) for a, c in _badges], flush=True)
    write_ass(scaled, ass, badges=_badges)
    hook = esc(script["hook"].strip()[:60])
    vf = (f"[0:v]eq=contrast=1.08:saturation=1.12,vignette=PI/5,subtitles={ass},"
          f"drawtext=fontfile={FONT}:text='{esc(handle)}':fontsize=40:fontcolor=white@0.75:borderw=3:bordercolor=black@0.6:x=60:y=230,"
          f"drawbox=x=0:y=0:w=iw*t/{total:.2f}:h=10:color=yellow@0.9:t=fill[v]")
    # audio: voice + soft pad (synth, royalty-free) + whoosh at start
    af = (f"[1:a]atempo={tempo:.4f},volume=1.0[vo];"
          "[2:a]volume=0.5[a1];[3:a]volume=0.4[a2];[4:a]volume=0.3[a3];[a1][a2][a3]amix=inputs=3:normalize=0,lowpass=f=900,volume=0.10,"
          f"afade=t=in:d=1,afade=t=out:st={max(total-LOOP_TAIL-0.8,0):.2f}:d=0.8[pad];"
          "[5:a]afade=t=out:st=0.3:d=0.3,volume=0.5[wh];"
          "[vo][pad][wh]amix=inputs=3:normalize=0:duration=longest[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", base, "-i", "voice.mp3"]
    for fq in (110, 164.81, 220):
        cmd += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", f"sine=frequency={fq}"]
    cmd += ["-f", "lavfi", "-t", "0.6", "-i", "anoisesrc=color=pink:amplitude=0.3",
            "-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=150)
    except subprocess.TimeoutExpired:
        print("final render timed out; retrying lite chain", flush=True)
        vf2 = f"[0:v]subtitles={ass},drawbox=x=0:y=0:w=iw*t/{total:.2f}:h=10:color=yellow@0.9:t=fill[v]"
        cmd2 = ["ffmpeg", "-y", "-loglevel", "error", "-i", base, "-i", "voice.mp3", "-filter_complex", vf2 + f";[1:a]atempo={tempo:.4f},volume=1.0[a]",
                "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
        run(cmd2)
    try:
        got = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                             '-of', 'default=nw=1:nk=1', out], text=True, timeout=30).strip())
        wh = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                      'stream=width,height', '-of', 'csv=p=0', out], text=True, timeout=30).strip()
        print(f"output size {wh} (must be {W}x{H})", flush=True)
        if wh.replace(' ', '') not in (f"{W},{H}", f"{W}x{H}"):
            raise SystemExit(f"FATAL: output {wh} is not vertical {W}x{H}; refusing to publish")
        print(f"final duration {got:.2f}s (target 12-18s)", flush=True)
        if not (11.5 <= got <= 18.5):
            print(f"WARNING: final duration {got:.2f}s is outside the 12-18s band", flush=True)
    except Exception as e:
        print("duration probe failed:", e, flush=True)
    try:
        def _frame(t, path):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", out, "-frames:v", "1",
                            "-vf", "scale=32:32,format=gray", "-f", "rawvideo", path], check=True, timeout=60)
            return open(path, "rb").read()
        f0 = _frame(0.0, "chk0.raw")
        f1 = _frame(max(total - 0.04, 0.0), "chk1.raw")
        if f0 and len(f0) == len(f1):
            mad = sum(abs(a - b) for a, b in zip(f0, f1)) / len(f0)
            print(f"loop check: first vs last frame mean abs diff {mad:.1f}/255", flush=True)
            if mad > 25:
                raise SystemExit(f"FATAL: last frame does not match the opening frame (diff {mad:.1f}); refusing to publish")
        else:
            print("loop check skipped: frame extraction returned nothing", flush=True)
    except SystemExit:
        raise
    except Exception as e:
        print("loop check error:", e, flush=True)
    # thumbnail: frame at 1.0s with big text
    thumb = "thumb.jpg"
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.0", "-i", out, "-frames:v", "1",
         "-vf", f"drawtext=fontfile={FONT}:text='{esc(script['hook'].strip()[:26].rsplit(' ',1)[0].upper() if len(script['hook'].strip())>26 else script['hook'].strip().upper())}':fontsize=64:fontcolor=yellow:borderw=6:bordercolor=black:x=(w-text_w)/2:y=h/2",
         thumb])
    return out, thumb







