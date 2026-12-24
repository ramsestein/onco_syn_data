# -*- coding: utf-8 -*-
"""Cliente mínimo de DeepSeek (formato OpenAI, modo JSON) y validador del formato de extracción.

DeepSeek garantiza JSON válido, no que cumpla el esquema: por eso se valida aquí y se reintenta.
"""
import http.client, json, os, time, urllib.error, urllib.request
from datetime import datetime, timezone
ALIAS = {"dfs": "dfs_rfs", "rfs": "dfs_rfs", "ttp": "otro"}          # abreviaturas que el modelo usa en vez de la opción
URL = "https://api.deepseek.com/chat/completions"
ESPERA_MAX = 450                                                     # s; una respuesta normal tarda 1-4 minutos
PRESUPUESTO = None                                                   # lo pone 10_corpus.py: tope de gasto y horario
ESPERAS = (5, 15, 30, 60, 120, 240, 300, 300)                        # fallos pasajeros (red, saturación): no gastan intentos


def hora_punta(t=None):
    """L-V 01-04 y 06-10 UTC: precio doble (no descuenta los festivos chinos)."""
    t = t or datetime.now(timezone.utc)
    return t.weekday() < 5 and (1 <= t.hour < 4 or 6 <= t.hour < 10)


def errores(x, s, ruta="$"):
    """Lista de incumplimientos del esquema. Corrige en el sitio lo inocuo: números o null donde va texto, y claves de más."""
    out = []
    if s["type"] == "object":
        if not isinstance(x, dict):
            return [f"{ruta}: no es un objeto"]
        for k in list(x):
            if k not in s["properties"]:
                del x[k]
        for k, sub in s["properties"].items():
            if k not in x:
                out.append(f"{ruta}.{k}: falta")
                continue
            if sub["type"] == "string" and not isinstance(x[k], str):
                if x[k] is None:
                    x[k] = "no_consta" if "no_consta" in sub.get("enum", []) else ""
                elif isinstance(x[k], (int, float)) and not isinstance(x[k], bool):
                    x[k] = str(x[k])
            if isinstance(x[k], str) and x[k] not in sub.get("enum", [x[k]]) and ALIAS.get(x[k].lower()) in sub["enum"]:
                x[k] = ALIAS[x[k].lower()]
            out += errores(x[k], sub, f"{ruta}.{k}")
    elif s["type"] == "array":
        if not isinstance(x, list):
            return [f"{ruta}: no es una lista"]
        for i, v in enumerate(x):
            out += errores(v, s["items"], f"{ruta}[{i}]")
    elif s["type"] == "string":
        if not isinstance(x, str):
            out.append(f"{ruta}: no es texto")
        elif "enum" in s and x not in s["enum"]:
            out.append(f"{ruta}: '{x[:40]}' no es una opción válida")
    elif s["type"] == "boolean" and not isinstance(x, bool):
        out.append(f"{ruta}: no es booleano")
    return out


def reparar_enums(x, s):
    """Último recurso: una opción no válida pasa a "no_consta" u "otro". Devuelve cuántas ha cambiado."""
    n = 0
    if s["type"] == "object":
        for k, sub in s["properties"].items():
            if sub["type"] == "string" and "enum" in sub and x[k] not in sub["enum"]:
                x[k] = next((d for d in ("no_consta", "otro") if d in sub["enum"]), x[k])
                n += 1
            else:
                n += reparar_enums(x[k], sub)
    elif s["type"] == "array":
        n = sum(reparar_enums(v, s["items"]) for v in x)
    return n


def pedir(sistema, usuario, esquema, esfuerzo, max_tokens, intentos=3):
    """(modelo, stop, uso, datos, incidencias)"""
    uso = {"entrada": 0, "salida": 0, "cache_lectura": 0, "cache_escritura": 0}
    sis = sistema + "\n\nFORMATO DE SALIDA\nResponde solo con un objeto json que cumpla este JSON Schema, con todas las claves:\n" + \
        json.dumps(esquema, ensure_ascii=False)
    inc, modelo, stop, i, esperas = [], "deepseek-flash", "error", -1, list(ESPERAS)
    while i < intentos - 1:
        i += 1
        cuerpo = {"model": "deepseek-flash", "max_tokens": max_tokens, "response_format": {"type": "json_object"},
                  "thinking": {"type": "enabled"}, "reasoning_effort": esfuerzo,
                  "messages": [{"role": "system", "content": sis}, {"role": "user", "content": usuario}]}
        req = urllib.request.Request(URL, json.dumps(cuerpo).encode(), {
            "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]})
        P = PRESUPUESTO
        res = P.antes(len(sis) + len(usuario), max_tokens) if P else 0
        try:
            with urllib.request.urlopen(req, timeout=ESPERA_MAX) as resp:
                r = json.loads(resp.read().decode("utf-8").strip())
            r["usage"]["prompt_tokens"], r["usage"]["completion_tokens"]
        except urllib.error.HTTPError as e:
            inc.append(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:150]}")
            if P:
                P.despues(res)
                if e.code in (401, 402, 403):
                    P.parar(f"la cuenta de DeepSeek rechaza las peticiones (HTTP {e.code})")
            if e.code not in (429, 500, 502, 503, 504) or not esperas:
                break
            time.sleep(esperas.pop(0))
            i -= 1
            continue
        except (OSError, ValueError, KeyError, http.client.HTTPException) as e:
            inc.append(f"{type(e).__name__}: {str(e)[:100]}")
            sin_conexion = isinstance(e, urllib.error.URLError) and not isinstance(e.reason, TimeoutError)
            if P:
                P.despues(res, desconocido=not sin_conexion)      # si se cortó a medias, quizá se cobró
            if sin_conexion and esperas:
                time.sleep(esperas.pop(0))
                i -= 1
            continue
        if P:
            P.despues(res, r["usage"])
        u, hit = r["usage"], r["usage"].get("prompt_cache_hit_tokens", 0)
        uso["entrada"] += u["prompt_tokens"] - hit
        uso["cache_lectura"] += hit
        uso["salida"] += u["completion_tokens"]
        modelo, stop = r["model"], r["choices"][0]["finish_reason"]
        if stop != "stop":
            inc.append("corte: " + stop)
            continue
        try:
            d = json.loads(r["choices"][0]["message"]["content"])
        except ValueError:
            inc.append("respuesta vacía o JSON no válido")
            continue
        e = errores(d, esquema)
        if e and i == intentos - 1 and all("opción válida" in x for x in e):
            inc.append(f"{reparar_enums(d, esquema)} opciones no válidas reparadas")
            e = []
        if not e:
            return modelo, "end_turn", uso, d, inc
        inc.append(f"formato incumplido ({len(e)}): " + "; ".join(e[:3]))
        stop = "formato"
    return modelo, stop, uso, None, inc
