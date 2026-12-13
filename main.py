"""One run = one Short. Picks an unused idea, writes script, voices, edits, uploads, logs."""
import json, os, random, re, sys, time, datetime, traceback, hashlib
def h(t): return hashlib.sha256(t.encode()).hexdigest()[:16]
import script_generator, voice, video_maker, uploader

SAMPLE = {"hook": "Si ganas poco y no ahorras nada, probablemente cometes este error.", "body": "La mayoría paga primero todo lo demás y guarda lo que sobra, y casi nunca sobra nada. La idea es al revés: el día que cobras, aparta primero una parte fija, por ejemplo 500 pesos de 15 mil, y vive con el resto. Después de un año tienes 6 mil pesos sin sentir que hiciste un gran sacrificio.",
          "cta": "Sigue el canal para más hábitos de dinero simples.", "title": "El Error Que Te Impide Ahorrar", "description_line": "Pagarte primero cambia el orden y el resultado.",
          "tags": ["ahorro"], "visual_queries": ["money", "coins in a jar", "person counting bills"]}


def load(p, default):
    return json.load(open(p)) if os.path.exists(p) else default


def main():
    dry = "--dry-run" in sys.argv or os.getenv("DRY_RUN") == "true"
    sample = "--sample" in sys.argv
    # The bank IS the queue: only a facts-bank entry that carries sources can be scheduled,
    # so the LLM path can never ship a video with an unsourced description.
    bank = json.load(open("facts_bank.json"))
    log = load("uploaded.json", [])
    used = {str(x.get("idea")) for x in log}

    def _num(k):
        m = re.search(r"(\d+)", str(k))
        return int(m.group(1)) if m else 0

    unused = sorted([k for k, v in bank.items() if str(k) not in used and (v.get("sources") or [])], key=_num)
    if not unused:
        print("::error::no unused sourced bank entries left. Add entries with sources to facts_bank.json; "
              "the channel publishes nothing until the bank is refilled.", flush=True)
        return 1
    print(f"bank: {len(unused)} unused sourced entries left (next id {unused[0]})", flush=True)
    if len(unused) <= 12:
        print(f"::warning::bank low - {len(unused)} unused sourced entries left", flush=True)
    _k = unused[0]
    idea = {"id": int(_k) if str(_k).isdigit() else _k, "hook": bank[_k].get("hook", ""), "topic": bank[_k].get("title", "")}
    styles = json.load(open("styles.json"))
    style = styles[len(log) % len(styles)]  # one art style per video, rotating
    titles = [x["title"] for x in log]
    try:
        s = dict(SAMPLE, text=" ".join([SAMPLE["hook"], SAMPLE["body"], SAMPLE["cta"]])) if sample else script_generator.generate(idea, titles)
        # never upload same script/title twice
        if s["title"].lower() in (t.lower() for t in titles) or any(x.get("script_hash") == h(s["text"]) for x in log):
            raise RuntimeError("duplicate script/title")
        s["style"] = style
        if all(k in s for k in ("hook", "body", "cta")) and any(k in (s["title"] + " " + idea.get("hook", "")).lower() for k in ("navidad", "regalo", "presupuesto")):
            s["cta"] = s["cta"].rstrip() + " Si quieres una plantilla, hay un enlace en el perfil del canal."
            s["text"] = " ".join([s["hook"], s["body"], s["cta"]])
        timings = voice.make(s["text"], len(log))
        out, thumb = video_maker.make(s, timings, handle=os.getenv("CHANNEL_HANDLE", "@MindLoop"))
        if dry:
            print("DRY RUN done:", out); return 0
        vid = None
        for attempt in range(3):  # retry after 30 min on failure
            try:
                vid = uploader.upload(out, thumb, s); break
            except Exception as e:
                msg = f"{datetime.datetime.utcnow().isoformat()} upload attempt {attempt+1} failed: {e}\n"
                print(msg); open("errors.log", "a").write(msg)
                if attempt < 2: time.sleep(120)
        if not vid:
            return 1
        log.append({"idea": idea["id"], "style": style["id"], "hook": idea["hook"], "title": s["title"], "video_id": vid, "url": f"https://youtube.com/shorts/{vid}",
                    "format": s.get("format"), "script_hash": h(s["text"]), "at": datetime.datetime.utcnow().isoformat()})
        json.dump(log, open("uploaded.json", "w"), indent=2)
        print("Uploaded", vid); return 0
    except Exception:
        open("errors.log", "a").write(f"{datetime.datetime.utcnow().isoformat()} {idea['id']}: {traceback.format_exc()}\n")
        raise


if __name__ == "__main__":
    sys.exit(main())


