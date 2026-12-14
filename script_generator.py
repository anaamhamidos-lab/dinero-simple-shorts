"""Writes one original script with an LLM (Groq free tier, or OpenAI)."""
import json, os, random, re, requests
import time

FORMATS = [
    "un mito derribado: abre nombrando una creencia popular sobre el dinero, luego corrígela con 3 ideas",
    "un escenario 'tú': pon al espectador en un momento cotidiano de gasto y explica qué pasa con su dinero, en 3 ideas",
    "una mini-historia: una anécdota corta y cotidiana sobre dinero, luego 2 ideas que conectan con ella",
    "un conteo: 'tres cosas que pasan cuando...' con 3 ideas numeradas",
    "pregunta y respuesta: haz una pregunta curiosa sobre dinero y respóndela en 3 pasos",
    "un mini-reto: una acción pequeña que el espectador puede hacer hoy, con 3 ideas de por qué funciona",
]
RULES = """Eres guionista de YouTube Shorts en español neutro latinoamericano (entendible en México, Colombia, Argentina y España). Guiones 100% originales, factuales y aptos para anunciantes.
Reglas duras:
- Español neutro, palabras simples, 28 a 40 palabras en total, estilo hablado. El video dura 12 a 18 segundos: si te pasas de 40 palabras no entra.
- PAGO PRIMERO: la primera frase ya es el resultado, el número o el error. Si el gancho que te doy no trae uno, el cuerpo abre con el número o el resultado en sus primeras 6 palabras. Nada de saludo, de "en este video", del nombre del canal ni de anunciar de qué vas a hablar.
- CIERRE EN BUCLE: handback es la última frase que se oye, 3 a 6 palabras que repiten la pregunta del gancho, para que el video vuelva a empezar sin que se note el final. El CTA va justo antes del handback.
- Estructura: GANCHO (te lo doy, úsalo EXACTO como primera frase), CUERPO (1 o 2 ideas, cada una con un número fácil), CIERRE (última frase exacta: "Sigue el canal para más hábitos de dinero simples.").
- Solo educación financiera general. NO des consejo de inversión, no nombres productos, bancos, criptomonedas, brokers ni apps de apuestas. No prometas rendimientos ni "hazte rico". No cites estudios, cifras de mercado ni leyes de un país si no estás seguro. Los ejemplos numéricos se dicen como ejemplos ("por ejemplo, si ganas 15 mil pesos...").
- Cada guion debe tener un ángulo, ejemplo y números distintos a los videos anteriores (se te pasan los títulos previos). Nada de plantillas repetidas.
- Sin política, sin insultos, sin medicina, sin juegos de azar.
- Si el gancho exagera, mantenlo palabra por palabra y matiza en el cuerpo.
- Retención: nada de relleno ni preparación; entra directo al punto desde la primera idea. La última idea antes del cierre debe reconectar con el gancho para que el video se repita bien en bucle.
- Título: promesa directa o número + beneficio para el espectador (el estilo que nos funciona: "Págate primero, aunque empieces con poco"), nunca etiquetas abstractas de tema.
- Nunca contenido sobre pornografía, religión, política, Israel, ni sobre minorías religiosas, ideológicas o sexuales.
Devuelve SOLO JSON con: hook, body, cta, handback, title (máx 70 caracteres, en español, sin hashtags), description_line, tags (6 en español), visual_queries (6 frases cortas en inglés para clips stock: la PRIMERA debe mostrar la imagen central del gancho; dinero, ahorro, ciudad, familia, compras, sin marcas)."""


def _gemini(prompt: str) -> str:
    key = os.environ["GEMINI_API_KEY"]
    last = None
    for m in ("gemini-3.8-flash", "gemini-flash-latest"):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                              headers={"x-goog-api-key": key}, timeout=60,
                              json={"systemInstruction": {"parts": [{"text": RULES}]},
                                    "contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9}})
            print("LLM gemini", m, r.status_code, flush=True)
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last = e
            print("gemini failed:", m, str(e)[:150], flush=True)
    raise RuntimeError(f"gemini unavailable: {last}")


def _openai_payload(raw: str) -> str:
    """Assistant text from a plain JSON body, or from a streamed SSE / NDJSON body."""
    try:
        d = json.loads(raw)
        return (d["choices"][0]["message"].get("content") or "").strip()
    except Exception:
        pass
    parts, last = [], None
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        if not line or line == "[DONE]":
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        ch = (d.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        if isinstance(msg, dict) and msg.get("content"):
            last = msg["content"]
        delta = ch.get("delta") or {}
        if isinstance(delta, dict) and delta.get("content"):
            parts.append(delta["content"])
    if last:
        return last.strip()
    return "".join(parts).strip()


def _openai_style(u, k, m, prompt):
    msgs = [{"role": "system", "content": RULES}, {"role": "user", "content": prompt}]
    body = {"model": m, "temperature": 0.9, "messages": msgs}
    if "pollinations" not in u:
        body["response_format"] = {"type": "json_object"}
    else:
        body["seed"] = random.randint(1, 10**9)
    if "models.github.ai" in u:
        body.pop("response_format", None)
        body["messages"][-1]["content"] += "\nReturn ONLY one JSON object, no markdown fences."
    r = requests.post(u, headers={"Authorization": f"Bearer {k}"}, timeout=90, json=body)
    print("LLM", u.split("/")[2], r.status_code, flush=True)
    r.raise_for_status()
    txt = _openai_payload(r.text)
    if not txt:
        print("empty completion from", u.split("/")[2], "body len", len(r.text or ""), repr((r.text or "")[:200]), flush=True)
        raise RuntimeError("empty completion")
    return txt


def _llm(prompt: str) -> str:
    """Try every available backend until one returns parseable JSON."""
    prompt = prompt + f"\n(variation id {random.randint(1, 10**6)})"
    tries = []
    if os.getenv("GEMINI_API_KEY"):
        tries.append(lambda: _gemini(prompt))
    if os.getenv("GROQ_API_KEY"):
        tries.append(lambda: _openai_style("https://api.groq.com/openai/v1/chat/completions", os.environ["GROQ_API_KEY"], "llama-3.3-70b-versatile", prompt))
    if os.getenv("GITHUB_TOKEN"):
        tries.append(lambda: _openai_style("https://models.github.ai/inference/chat/completions", os.environ["GITHUB_TOKEN"], "openai/gpt-4.1-mini", prompt))
    if os.getenv("OPENAI_API_KEY"):
        tries.append(lambda: _openai_style("https://api.openai.com/v1/chat/completions", os.environ["OPENAI_API_KEY"], "gpt-4o-mini", prompt))
    tries.append(lambda: _openai_style("https://text.pollinations.ai/openai", "none", "openai", prompt))
    tries.append(lambda: _openai_style("https://text.pollinations.ai/openai", "none", "openai", prompt))
    last = None
    for f in tries:
        for _attempt in (1, 2):
            try:
                txt = f()
                i, j = txt.find("{"), txt.rfind("}")
                if i >= 0 and j > i:
                    cand = txt[i:j + 1]
                    json.loads(cand)
                    return cand
                last = RuntimeError("no JSON object in the response")
                print("LLM backend returned no JSON object", flush=True)
            except Exception as e:
                last = e
                print("LLM backend failed:", str(e)[:150], flush=True)
            time.sleep(4)
    raise RuntimeError(f"LLM unavailable: {last}")


def words(s): return len(re.findall(r"\b[\w']+\b", s))


def _generate_llm(idea: dict, recent_titles: list[str]) -> dict:
    fmt = random.choice(FORMATS)
    prompt = (f"Topic: {idea['topic']}\nExact hook (first sentence): {idea['hook']}\nFormat for the body: {fmt}\n"
              f"Accuracy note: {idea.get('caution', 'none')}\n"
              f"Do not reuse the wording of these recent titles: {recent_titles[-15:]}")
    for _ in range(4):
        try:
            d = json.loads(_llm(prompt))
            d["hook"] = idea["hook"]
            text = f"{d['hook'].strip()} {d['body'].strip()} {d['cta'].strip()} {(d.get('handback') or '').strip()}".strip()
            if 26 <= words(text) <= 46 and d["cta"].strip().lower().startswith("sigue el canal"):
                d["text"] = text
                d["format"] = fmt
                return d
        except Exception as e:  # retry on bad JSON / API hiccup
            print("script retry:", e)
    raise RuntimeError("Could not produce a valid script")


BANK_PATH = "facts_bank.json"


def _shingles(s, n=3):
    w = [x for x in re.sub(r"[^a-z0-9áéíóúñü ]", " ", (s or "").lower()).split() if x]
    return {" ".join(w[i:i + n]) for i in range(max(len(w) - n + 1, 0))}


def loop_gate(hook, text):
    """On loop the viewer hears the last line and then the first line back to back.
    Reject a last line that repeats a phrase from the opening: it reads as a stutter,
    not a continuation."""
    parts = [p for p in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if p.strip()]
    if not parts:
        raise RuntimeError("loop gate: empty script")
    last = parts[-1]
    overlap = _shingles(hook) & _shingles(last)
    if overlap:
        raise RuntimeError("loop gate: last line repeats the opening (%r); rewrite the close so it hands off"
                           % sorted(overlap)[0])


def sources_block(entry_id, entry, label="Fuentes:"):
    """Every shipped entry names the source behind each claim, with the sentence it supports.
    An entry with no sources does not ship."""
    src = entry.get("sources") or []
    if not src:
        raise RuntimeError("bank entry %s has no sources; an unsourced entry does not ship" % entry_id)
    lines = [label]
    for s in src:
        for k in ("publisher", "title", "year", "supports"):
            if not str(s.get(k) or "").strip():
                raise RuntimeError("bank entry %s has a source missing %s" % (entry_id, k))
        lines.append('- %s, "%s" (%s). Supports: "%s"' % (s["publisher"].strip(), s["title"].strip(),
                                                          str(s["year"]).strip(), s["supports"].strip()))
    return "\n".join(lines)


def template_script(idea):
    """Deterministic script from the curated facts bank: no network, no key, no rate limits.
    Shape: kill the common advice, bounded promise with a real number, save prompt,
    three numbered steps each answering the objection the viewer already has, closing question."""
    try:
        bank = json.load(open(BANK_PATH))
    except Exception:
        return None
    e = bank.get(str(idea.get("id")))
    if not e:
        return None
    points = [p.strip() for p in (e.get("points") or []) if p.strip()][:3]
    if len(points) < 3:
        return None
    hook = (e.get("hook") or idea.get("hook") or "").strip()
    promise = (e.get("promise") or "").strip()
    save = (e.get("save_prompt") or "").strip()
    objections = [o.strip() for o in (e.get("objections") or [])]
    steps = []
    for i, p in enumerate(points):
        obj = objections[i] if i < len(objections) else ""
        steps.append((p + (" " + obj if obj else "")).strip())
    close = (e.get("close_question") or e.get("close") or e.get("cta") or "Follow for more mind facts.").strip()
    body = " ".join(steps)
    text = " ".join(x for x in (hook, promise, save, body, close) if x).strip()
    loop_gate(hook, text)
    desc = (e.get("description_line") or "").strip()
    desc = (desc + "\n\n" + sources_block(idea.get("id"), e)).strip()
    return {"hook": hook, "body": body, "cta": close, "text": text,
            "title": e.get("title") or hook.rstrip("."),
            "points": points,
            "promise": promise, "save_prompt": save,
            "description_line": desc,
            "tags": e.get("tags", []),
            "visual_queries": e.get("visual_queries") or idea.get("visual_queries") or ["brain", "city night", "person thinking"],
            "format": e.get("format") or "three sourced points", "source": e.get("source", "")}


def generate(idea: dict, recent_titles: list[str]) -> dict:
    """Facts bank first unless the LLM is explicitly asked for; the LLM is never required."""
    mode = os.getenv("SCRIPT_MODE", "").lower()
    if mode not in ("template", "bank", "deterministic"):
        try:
            return _generate_llm(idea, recent_titles)
        except Exception as e:
            print("LLM script failed, falling back to the facts bank:", str(e)[:150], flush=True)
    s = template_script(idea)
    if s:
        print("script source: facts bank entry", idea.get("id"), "|", s.get("source", ""), flush=True)
        return s
    raise RuntimeError("No facts bank entry for idea %s and the LLM did not answer" % idea.get("id"))



