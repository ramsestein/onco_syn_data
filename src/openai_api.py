# -*- coding: utf-8 -*-
"""Cliente mínimo de OpenAI (Responses API) con salida estructurada estricta."""
import json, os, time, urllib.error, urllib.request
URL = "https://api.openai.com/v1/responses"


def pedir(modelo, sistema, usuario, esquema, esfuerzo, max_tokens, intentos=3):
    """(modelo, stop, uso, datos, incidencias)"""
    uso = {"entrada": 0, "salida": 0, "cache_lectura": 0, "cache_escritura": 0}
    cuerpo = {"model": modelo, "instructions": sistema, "input": usuario, "max_output_tokens": max_tokens, "store": False,
              "reasoning": {"effort": esfuerzo},
              "text": {"format": {"type": "json_schema", "name": "extraccion", "strict": True, "schema": esquema}}}
    inc, stop = [], "error"
    for i in range(intentos):
        req = urllib.request.Request(URL, json.dumps(cuerpo).encode(), {
            "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=900).read())
        except urllib.error.HTTPError as e:
            try:
                det = json.loads(e.read()).get("error", {})
                det = f"{det.get('code')} {det.get('param')}" + (f" {det.get('message', '')[:250]}" if e.code == 400 else "")
            except ValueError:
                det = ""
            inc.append(f"HTTP {e.code}: {det}")          # en un 401 el mensaje puede traer parte de la clave: no se guarda
            stop = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503) or "insufficient_quota" in det or "credit_balance" in det:
                break
            time.sleep(8 * (i + 1))
            continue
        except (OSError, ValueError) as e:
            inc.append(f"{type(e).__name__}: {str(e)[:100]}")
            continue
        u = r["usage"]
        d = u.get("input_tokens_details") or {}
        lec, esc = d.get("cached_tokens") or 0, d.get("cache_write_tokens") or 0
        for k, v in (("entrada", u["input_tokens"] - lec - esc), ("cache_lectura", lec), ("cache_escritura", esc), ("salida", u["output_tokens"])):
            uso[k] += v
        partes = [c for o in r["output"] if o["type"] == "message" for c in o["content"]]
        if any(c["type"] == "refusal" for c in partes):
            return r["model"], "refusal", uso, None, inc
        if r["status"] != "completed":
            stop = str((r.get("incomplete_details") or {}).get("reason") or r["status"])
            inc.append("corte: " + stop)
            break
        return r["model"], "end_turn", uso, json.loads("".join(c["text"] for c in partes if c["type"] == "output_text")), inc
    return modelo, stop, uso, None, inc
