# -*- coding: utf-8 -*-
"""Extracción (Claude, DeepSeek u OpenAI) de los artículos de la muestra de revisión.

Por defecto NO envía nada: prepara las peticiones y estima el coste. Con --ejecutar llama a la API (se cobra).
Los artículos cuyo texto no cabría se detienen con error: nunca se recorta en silencio.

Salida: salida/extraccion/<version>/<modelo>/<PMCID>.json  (reanudable)
Uso:    05_extraer.py --tanda 1 [--modelo claude-opus-5-6] [--ejecutar]
"""
import argparse, csv, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import articulo as A                                       # noqa: E402
import deepseek as DS                                      # noqa: E402
import formato as F                                        # noqa: E402
import openai_api as OA                                    # noqa: E402

PRECIO = {"claude-opus-5-6": (4, 20), "claude-sonnet-5-6": (2, 10), "claude-haiku-5-5": (0.10, 0.50),
          "deepseek-flash": (0.15, 0.60), "deepseek-flash-low": (0.15, 0.60), "gpt-6-luna": (0.10, 0.50)}   # $/M, dic-2026
MAX_TOKENS = 64000


def peticion(r, modelo, esfuerzo, parte=0, grupos=None):
    a = A.leer(os.path.join(RAIZ, "data", "xml", r["pmcid"] + ".xml"))
    pedido = "" if r["diseno"] == "casos" else "\n\n" + (
        F.PEDIDO_1 if parte == 0 else F.PEDIDO_2 + json.dumps(grupos, ensure_ascii=False))
    return dict(model=modelo, max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": F.sistema(r["diseno"]), "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": "<articulo>\n" + A.texto(a) + "\n</articulo>" + pedido}],
                output_config={"effort": esfuerzo, "format": {"type": "json_schema", "schema": F.PARTES[r["diseno"]][parte]}})


CLAVES = {"claude": ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY"), "deepseek": ("DEEPSEEK_API_KEY",), "gpt": ("OPENAI_API_KEY",)}


def pedir(cli, pet):
    if pet["model"].startswith("gpt"):
        m, stop, uso, datos, inc = OA.pedir(pet["model"], pet["system"][0]["text"], pet["messages"][0]["content"],
                                            pet["output_config"]["format"]["schema"], pet["output_config"]["effort"], MAX_TOKENS)
        if inc:
            print("  aviso:", " | ".join(inc), flush=True)
        return m, stop, uso, datos
    if pet["model"].startswith("deepseek"):
        esf = "low" if pet["model"].endswith("-low") else "high"      # DeepSeek convierte "medium" en "high"
        m, stop, uso, datos, inc = DS.pedir(pet["system"][0]["text"], pet["messages"][0]["content"],
                                            pet["output_config"]["format"]["schema"], esf, MAX_TOKENS)
        if inc:
            print("  aviso:", " | ".join(inc), flush=True)
        return m, stop, uso, datos
    with cli.messages.stream(**pet) as s:
        m = s.get_final_message()
    u = m.usage
    uso = {"entrada": u.input_tokens, "salida": u.output_tokens, "cache_lectura": u.cache_read_input_tokens or 0,
           "cache_escritura": u.cache_creation_input_tokens or 0}
    datos = json.loads([b.text for b in m.content if b.type == "text"][-1]) if m.stop_reason == "end_turn" else None
    return m.model, m.stop_reason, uso, datos


def llamar(cli, r, pet, dst):
    t0, esf = time.time(), pet["output_config"]["effort"]
    modelo, stop, uso, e = pedir(cli, pet)
    if e and r["diseno"] == "estudios":
        dos = {"grupos_nuevos": [], "supervivencia": [], "efectos": [], "relaciones": []}
        if e["aplicable"]:
            _, stop, u2, dos = pedir(cli, peticion(r, pet["model"], esf, 1, e["grupos"]))
            uso = {k: uso[k] + u2[k] for k in uso}
        if dos:
            ids = {g["id"] for g in e["grupos"]}
            e["grupos"] += [g for g in dos.pop("grupos_nuevos") if g["id"] not in ids]
            e.update(dos)
        else:
            e = None
    # un corte (max_tokens, refusal, schema_enforcement_failed) se guarda aparte y se reintenta al volver a lanzar
    out = {"pmcid": r["pmcid"], "diseno": r["diseno"], "titulo": r["titulo"], "modelo": modelo, "version": F.VERSION,
           "esfuerzo": esf, "stop": stop, "segundos": round(time.time() - t0), "uso": uso, "extraccion": e}
    fin = os.path.join(dst, r["pmcid"] + (".json" if e else ".fallo.json"))
    with open(fin + ".tmp", "w", encoding="utf-8") as f:                      # nunca queda un .json a medias
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(fin + ".tmp", fin)
    return out


def cargar_clave(ruta, prov):
    """Carga solo la clave del proveedor que toca en memoria desde un .env o un fichero con solo la clave. Nunca la muestra."""
    with open(ruta, encoding="utf-8-sig") as f:
        txt = f.read()
    for l in txt.splitlines():
        k, s, v = l.strip().removeprefix("export ").partition("=")
        if s and k.strip() in CLAVES[prov]:
            os.environ[CLAVES[prov][0]] = v.strip().strip("\"'")
            return
    if prov == "claude" and "=" not in txt and len(txt.split()) == 1:
        os.environ["ANTHROPIC_API_KEY"] = txt.strip()
        return
    sys.exit("El fichero indicado no contiene la clave de ese proveedor")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tanda", type=int, default=1)
    ap.add_argument("--pmcid", help="solo estos, separados por comas")
    ap.add_argument("--modelo", default="claude-opus-5-6", choices=sorted(PRECIO))
    ap.add_argument("--esfuerzo", default="medium")
    ap.add_argument("--clave-de", help="fichero .env del que cargar la clave (no se muestra ni se copia)")
    ap.add_argument("--ejecutar", action="store_true")
    a = ap.parse_args()
    with open(os.path.join(RAIZ, "config", "muestra_revision.csv"), encoding="utf-8") as f:
        filas = [r for r in csv.DictReader(f) if (r["pmcid"] in a.pmcid.split(",") if a.pmcid else int(r["tanda"]) == a.tanda)]
    dst = os.path.join(RAIZ, "salida", "extraccion", F.VERSION, a.modelo)
    os.makedirs(dst, exist_ok=True)
    pend = [(r, peticion(r, a.modelo, a.esfuerzo)) for r in filas if not os.path.exists(os.path.join(dst, r["pmcid"] + ".json"))]
    ent = [(len(p["system"][0]["text"]) + len(p["messages"][0]["content"])) / 3 for _, p in pend]     # ~3 caracteres/token
    pe, ps = PRECIO[a.modelo]
    prov = a.modelo.split("-")[0]
    ds = prov == "deepseek"
    if ds and DS.hora_punta():
        pe, ps = 2 * pe, 2 * ps
        print("hora punta de DeepSeek: precio doble")
    sal = [(16000 if r["diseno"] == "estudios" else 7000) for r, _ in pend]                           # supuesto prudente
    print(f"{len(filas)} artículos, {len(pend)} pendientes | entrada ~{sum(ent):,.0f} tokens, salida ~{sum(sal):,} | "
          f"coste estimado {(sum(ent) * pe + sum(sal) * ps) / 1e6:.2f} $ con {a.modelo}")
    if not a.ejecutar:
        prev = os.path.join(RAIZ, "salida", "peticiones", F.VERSION)
        os.makedirs(prev, exist_ok=True)
        for r, p in pend:
            with open(os.path.join(prev, r["pmcid"] + ".txt"), "w", encoding="utf-8") as f:
                f.write(p["messages"][0]["content"])
        for d in {r["diseno"] for r, _ in pend}:
            with open(os.path.join(prev, f"_instrucciones_{d}.txt"), "w", encoding="utf-8") as f:
                f.write(F.sistema(d))
        print("No se ha enviado nada. Peticiones para revisar en", os.path.relpath(prev, RAIZ))
        return
    if ds and any(DS.hora_punta(datetime.now(timezone.utc) + timedelta(minutes=m)) for m in (0, 15)):
        sys.exit("DeepSeek está en hora punta o a menos de 15 minutos: no se envía nada (L-V 01-04 y 06-10 UTC).")
    if a.clave_de:
        cargar_clave(a.clave_de, prov)
    import anthropic
    cli = None if prov != "claude" else anthropic.Anthropic()

    def tarea(x):
        try:
            return llamar(cli, x[0], x[1], dst)
        except (anthropic.APIError, ValueError) as e:
            return {"pmcid": x[0]["pmcid"], "stop": f"{type(e).__name__}: {str(e)[:200]}", "uso": {}}
    gasto = 0
    with ThreadPoolExecutor({"claude": 4, "deepseek": 20, "gpt": 12}[prov]) as ex:
        for o in ex.map(tarea, pend):
            u = o["uso"]
            gasto += (u.get("entrada", 0) * pe + u.get("cache_escritura", 0) * pe * 1.25 + u.get("cache_lectura", 0) * pe * (0.02 if ds else 0.1)
                      + u.get("salida", 0) * ps) / 1e6
            print(o["pmcid"], o["stop"], u, flush=True)
    print(f"gasto aproximado {gasto:.2f} $")


if __name__ == "__main__":
    main()
