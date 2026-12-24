# -*- coding: utf-8 -*-
"""Descarga el XML y los metadatos de cada artículo desde el repositorio público oficial de PMC
(s3://pmc-oa-opendata, última versión). Verifica el md5 publicado. Reanudable.

Salida: data/xml/<PMCID>.xml, data/meta/<PMCID>.json, data/busqueda/descarga_fallos.csv
Uso: 02_descargar.py [--n 50] [--hilos 16]
"""
import argparse, csv, hashlib, http.client, json, os, re, threading, time
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = "pmc-oa-opendata.s3.amazonaws.com"
XML, META = os.path.join(RAIZ, "data", "xml"), os.path.join(RAIZ, "data", "meta")
_t = threading.local()


def bajar(ruta):
    """GET con conexión persistente por hilo. None si el fichero no existe."""
    for i in range(5):
        try:
            c = getattr(_t, "c", None)
            if c is None:
                c = _t.c = http.client.HTTPSConnection(HOST, timeout=40)
            c.request("GET", "/" + ruta)
            r = c.getresponse()
            datos = r.read()
            if r.status == 200:
                return datos
            if r.status in (403, 404):
                return None
        except Exception:
            _t.c = None
        time.sleep(1.5 * i)
    raise RuntimeError("sin respuesta")


def escribir(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "wb") as f:
        f.write(datos)
    os.replace(tmp, ruta)


def uno(pmc):
    rx, rm = os.path.join(XML, pmc + ".xml"), os.path.join(META, pmc + ".json")
    if os.path.exists(rx) and os.path.exists(rm):
        return pmc, "ya"
    try:
        lst = bajar(f"?list-type=2&prefix={pmc}.&delimiter=/")
        vs = [int(v) for v in re.findall(rb"<Prefix>PMC\d+\.(\d+)/</Prefix>", lst or b"")]
        if not vs:
            return pmc, "no_esta_en_repositorio"
        k = f"{pmc}.{max(vs)}"
        meta = bajar(f"{k}/{k}.json")
        x = bajar(f"{k}/{k}.xml")
        if not meta or not x:
            return pmc, "sin_xml"
        md5 = re.search(r"md5=([0-9a-f]{32})", json.loads(meta).get("xml_url") or "")
        if md5 and hashlib.md5(x).hexdigest() != md5.group(1):
            return pmc, "md5_no_coincide"
        escribir(rx, x)
        escribir(rm, meta)
        return pmc, "ok"
    except Exception as e:
        return pmc, "error:" + str(e)[:80]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int)
    ap.add_argument("--hilos", type=int, default=32)
    a = ap.parse_args()
    os.makedirs(XML, exist_ok=True)
    os.makedirs(META, exist_ok=True)
    with open(os.path.join(RAIZ, "data", "busqueda", "pmcids.txt"), encoding="utf-8") as f:
        ids = f.read().split()[: a.n]
    t0, cnt, fallos = time.time(), {}, []
    with ThreadPoolExecutor(a.hilos) as ex:
        for i, (p, e) in enumerate(ex.map(uno, ids), 1):
            c = e.split(":")[0]
            cnt[c] = cnt.get(c, 0) + 1
            if e not in ("ok", "ya"):
                fallos.append((p, e))
            if i % 2000 == 0:
                print(i, cnt, f"{time.time() - t0:.0f}s", flush=True)
    with open(os.path.join(RAIZ, "data", "busqueda", "descarga_fallos.csv"), "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([("pmcid", "motivo")] + fallos)
    print("FIN", len(ids), cnt, f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
