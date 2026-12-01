"""TTS: Gemini (voice Charon, natural) first, then edge-tts, then gTTS. Output voice.mp3."""
import asyncio, json, subprocess, re, os, base64, requests

VOICES = ["es-MX-JorgeNeural", "es-MX-DaliaNeural"]


def duration(path: str) -> float:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path], text=True)
    return float(out.strip())


async def _edge(text, voice, out):
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate="+10%", boundary="WordBoundary")
    timings = []
    with open(out, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                timings.append({"w": ch["text"], "s": ch["offset"] / 1e7, "e": (ch["offset"] + ch["duration"]) / 1e7})
    if not timings:
        raise RuntimeError("no word timings")
    return timings


def _gtts(text, out):
    from gtts import gTTS
    gTTS(text, lang="es", tld="com.mx").save("raw.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "raw.mp3", "-filter:a", "atempo=1.1", out], check=True)
    d = duration(out)
    toks = text.split()
    total = sum(len(t) + 1 for t in toks)
    t, timings = 0.0, []
    for tok in toks:
        l = (len(tok) + 1) / total * d
        timings.append({"w": tok, "s": t, "e": t + l})
        t += l
    return timings


STYLE = "Warm, curious, confident narrator, neutral Latin American Spanish (clear in Mexico, Colombia, Argentina and Spain), medium pace, short natural pauses at punctuation, light emphasis on numbers and key words. Read this:"


def _est_timings(text, d):
    toks = text.split()
    total = sum(len(t) + 2 for t in toks)
    t, out = 0.0, []
    for tok in toks:
        l = (len(tok) + 2) / total * d
        out.append({"w": tok, "s": t, "e": t + l})
        t += l
    return out


def _gemini(text, out):
    key = os.environ["GEMINI_API_KEY"]
    last = None
    for model in ("gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"):
        for attempt in range(3):
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key}, timeout=120,
                              json={"contents": [{"parts": [{"text": STYLE + " " + text}]}],
                                    "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}}}})
            if r.ok:
                try:
                    data = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                except Exception as e:
                    last = e; continue
                open("raw.pcm", "wb").write(base64.b64decode(data))
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "raw.pcm",
                                "-af", "silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-16:TP=-1.5", "-ar", "44100", out], check=True)
                return _est_timings(text, duration(out))
            last = f"{model} {r.status_code} {r.text[:150]}"
            print("gemini tts retry:", last, flush=True)
            import time; time.sleep(20)
    raise RuntimeError(last)


def make(text: str, index: int, out="voice.mp3") -> list[dict]:
    voice = VOICES[index % len(VOICES)]
    try:
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("no GEMINI_API_KEY")
        timings = _gemini(text, out)
    except Exception as e:
        print("Gemini TTS failed, using edge-tts:", e)
        try:
            timings = asyncio.run(_edge(text, voice, out))
        except Exception as e2:
            print("edge-tts failed, using gTTS:", e2)
            timings = _gtts(text, out)
    json.dump(timings, open("timings.json", "w"))
    return timings

