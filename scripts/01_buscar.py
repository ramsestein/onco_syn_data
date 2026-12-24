# -*- coding: utf-8 -*-
"""Congela la búsqueda: ejecuta config/busqueda.json en PubMed y guarda la lista de artículos.

Salida: data/busqueda/articulos.csv (pmid, casos, observacionales, ensayos) y pmcids.txt
        data/busqueda/registro.json (fecha, ecuaciones y recuentos)
"""
import csv, json, os, re, time, urllib.parse, urllib.request
from datetime import datetime

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
TRAMOS = [(1800, 2005), (2006, 2012), (2013, 2016), (2017, 2019), (2020, 2021), (2022, 2023), (2024, 2025), (2026, 2030)]


def pedir(ep, **k):
    for i in range(6):
        time.sleep(0.4)          # máximo 3 peticiones/s sin clave
        try:
            r = urllib.request.urlopen(URL + ep, urllib.parse.urlencode(k, doseq=True).encode(), timeout=60)
            return r.read().decode("utf-8")
        except Exception as e:
            err = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{ep}: {err}")


def buscar(q, **k):
    for i in range(5):
        r = json.loads(pedir("esearch.fcgi", db="pubmed", term=q, retmode="json", **k), strict=False)["esearchresult"]
        if "count" in r and "ERROR" not in r:
            return r
        time.sleep(2)
    raise RuntimeError(str(r)[:200])


def pmids(q):
    total, out = int(buscar(q, retmax=0)["count"]), set()
    for a, b in TRAMOS:
        r = buscar(f"({q}) AND {a}:{b}[dp]", retmax=9999)
        if int(r["count"]) > 9999:
            raise RuntimeError(f"tramo {a}-{b} con {r['count']} resultados: hay que partirlo")
        out |= set(r["idlist"])
    return total, out


def main():
    cfg = json.load(open(os.path.join(RAIZ, "config", "busqueda.json"), encoding="utf-8"))
    dst = os.path.join(RAIZ, "data", "busqueda")
    os.makedirs(dst, exist_ok=True)
    conj, reg = {}, {"fecha": datetime.now().isoformat(timespec="seconds"), "recuentos": {}, "config": cfg}
    for d, q in cfg["disenos"].items():
        total, conj[d] = pmids(f"{cfg['enfermedad']} AND {q} AND {cfg['acceso_abierto']}")
        reg["recuentos"][d] = {"pubmed": total, "recuperados": len(conj[d])}
        print(d, reg["recuentos"][d], flush=True)
    todos = sorted(set().union(*conj.values()), key=int)
    pmc = set()      # la correspondencia pmid-pmcid se toma después de los metadatos de cada artículo
    for i in range(0, len(todos), 1500):
        x = pedir("elink.fcgi", dbfrom="pubmed", db="pmc", linkname="pubmed_pmc", id=",".join(todos[i:i + 1500]))
        pmc |= {"PMC" + c for c in re.findall(r"<Link>\s*<Id>(\d+)</Id>", x)}
    with open(os.path.join(dst, "pmcids.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(pmc)))
    with open(os.path.join(dst, "articulos.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pmid"] + list(conj))
        for p in todos:
            w.writerow([p] + [int(p in conj[d]) for d in conj])
    reg["recuentos"]["total"], reg["recuentos"]["con_pmcid"] = len(todos), len(pmc)
    json.dump(reg, open(os.path.join(dst, "registro.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("total", len(todos), "con pmcid", len(pmc))


if __name__ == "__main__":
    main()
