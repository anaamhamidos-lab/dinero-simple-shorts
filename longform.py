"""Weekly long-form video (16:9 1920x1080, ~2-4 min): pre-authored script from longform_ideas.json,
TTS per paragraph, Mixkit b-roll, Pillow thumbnail, uploads via uploader.upload(..., shorts=False)."""
import json, os, random, subprocess, sys, time, datetime
import voice, uploader
from video_maker import mixkit_clips, run

W, H = 1920, 1080
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def thumb_from(frame, title, out="thumb.jpg"):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(frame).convert("RGB").resize((W, H))
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rectangle([0, int(H * 0.55), W, H], fill=(0, 0, 0, 165))
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    d = ImageDraw.Draw(im)
    words, lines, line = title.split(), [], ""
    for w in words:
        if len(line) + len(w) > 24:
            lines.append(line); line = w
        else:
            line = (line + " " + w).strip()
    lines.append(line)
    fs = 96 if max(len(l) for l in lines) <= 20 else 80
    f = ImageFont.truetype(FONT, fs)
    y = int(H * 0.60)
    for l in lines:
        d.text((70, y), l, font=f, fill=(255, 214, 0), stroke_width=4, stroke_fill=(0, 0, 0))
        y += fs + 22
    im.save(out, quality=90)
    return out


def main():
    dry = "--dry-run" in sys.argv or os.getenv("DRY_RUN") == "true"
    ideas = json.load(open("longform_ideas.json"))
    log = json.load(open("longform_uploaded.json")) if os.path.exists("longform_uploaded.json") else []
    pool = [i for i in ideas if i["id"] not in {x["idea"] for x in log} and i.get("status") != "needs_source"]
    if not pool:
        print("All long-form ideas used. Add more to longform_ideas.json.")
        return 1
    idea = pool[0]
    paras = idea["paragraphs"]
    chunks = []
    for i, p in enumerate(paras):
        out = f"chunk{i}.mp3"
        voice.make(p, 0, out=out)
        chunks.append(out)
    with open("vlist.txt", "w") as f:
        f.writelines(f"file '{os.path.abspath(c)}'\n" for c in chunks)
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "vlist.txt", "-c", "copy", "voice_full.mp3"])
    total = voice.duration("voice_full.mp3") + 0.5
    print("voice seconds:", round(total, 1), flush=True)
    workdir = "lfwork"
    os.makedirs(workdir, exist_ok=True)
    clips = mixkit_clips(list(idea.get("visual_queries") or []), 12, workdir)
    if not clips:
        print("no stock clips available")
        return 1
    n = 24
    seg_len = total / n + 0.15
    norm = []
    for i, c in enumerate(clips):
        out = os.path.join(workdir, f"norm{i}.mp4")
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},eq=brightness=-0.05:saturation=0.92,fps=30"
        run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", c, "-t", f"{seg_len:.2f}",
             "-vf", vf, "-an", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast", out])
        norm.append(out)
    order = [norm[i % len(norm)] for i in range(n)]
    random.shuffle(order)
    with open(os.path.join(workdir, "list.txt"), "w") as f:
        f.writelines(f"file '{os.path.abspath(s)}'\n" for s in order)
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(workdir, "list.txt"),
         "-t", f"{total:.2f}", "-c", "copy", "base.mp4"])
    with open("title.txt", "w") as f:
        f.write(idea["title"])
    fade = max(total - 2.0, 1)
    vf = (f"drawtext=fontfile={FONT}:textfile=title.txt:fontsize=72:fontcolor=white:borderw=4:bordercolor=black@0.7:"
          f"x=(w-text_w)/2:y=h*0.42:enable='lt(t,4)'")
    af = (f"[1:a]volume=1.0[vo];"
          f"sine=frequency=110:duration={total:.2f}[a1];sine=frequency=164.81:duration={total:.2f}[a2];"
          f"sine=frequency=220:duration={total:.2f}[a3];[a1][a2][a3]amix=inputs=3:normalize=0,lowpass=f=800,volume=0.07,"
          f"afade=t=in:d=2,afade=t=out:st={fade:.2f}:d=2[pad];[vo][pad]amix=inputs=2:normalize=0:duration=first[a]")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", "base.mp4", "-i", "voice_full.mp3",
         "-filter_complex", f"[0:v]{vf}[v];{af}", "-map", "[v]", "-map", "[a]",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "final.mp4"])
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", clips[0], "-frames:v", "1",
         "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "thumb_frame.jpg"])
    thumb_from("thumb_frame.jpg", idea.get("thumb_line") or idea["title"])  # short burned-in line, chosen before the render
    if dry:
        print("DRY RUN done: final.mp4 thumb.jpg")
        return 0
    # Every long-form description names the source behind each claim. An entry with no
    # sources does not ship, the same rule the shorts bank follows.
    src = idea.get("sources") or []
    if not src:
        raise SystemExit("longform idea %s has no sources; an unsourced long-form does not ship" % idea.get("id"))
    src_lines = ["Fuentes:"]
    for s in src:
        for k in ("publisher", "title", "year", "supports"):
            if not str(s.get(k) or "").strip():
                raise SystemExit("longform idea %s has a source missing %s" % (idea.get("id"), k))
        src_lines.append('- %s, "%s" (%s). Sostiene: "%s"' % (s["publisher"].strip(), s["title"].strip(),
                                                              str(s["year"]).strip(), s["supports"].strip()))
    desc_line = idea["description_line"].rstrip() + "\n\n" + "\n".join(src_lines)
    meta = {"title": idea["title"], "description_line": desc_line, "tags": idea.get("tags", [])}
    vid = None
    for attempt in range(3):
        try:
            vid = uploader.upload("final.mp4", "thumb.jpg", meta, shorts=False)
            break
        except Exception as e:
            msg = f"{datetime.datetime.utcnow().isoformat()} longform upload attempt {attempt+1} failed: {e}\n"
            print(msg, flush=True)
            open("errors.log", "a").write(msg)
            if attempt < 2:
                time.sleep(120)
    if not vid:
        return 1
    log.append({"idea": idea["id"], "title": idea["title"], "video_id": vid,
                "url": f"https://youtube.com/watch?v={vid}", "at": datetime.datetime.utcnow().isoformat()})
    json.dump(log, open("longform_uploaded.json", "w"), indent=2)
    print("uploaded:", vid)
    return 0


if __name__ == "__main__":
    sys.exit(main())


