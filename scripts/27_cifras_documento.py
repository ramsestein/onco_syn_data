# -*- coding: utf-8 -*-
"""Cifras del manuscrito que no salen de otros pasos -> results/cifras_documento.json

Resumen frente a texto completo: de cada dato extraído de un caso clínico se mira si está también en el resumen (abstract) del artículo.
 - mínimo: la cita literal que respalda el dato aparece en el resumen.
 - máximo: aparece la cita, el valor, la categoría o cualquier cifra del valor de dos dígitos o más, aunque pueda referirse a otra cosa.
Sobre 2.000 casos al azar (semilla fija).
"""
import collections as c, csv, json, os, random, re, sys
import xml.etree.ElementTree as ET
from multiprocessing import Pool
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
loc = lambda e: e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""      # noqa: E731
SOSO = re.compile(r"(?:1|\+|x|yes|no|s[ií]|present|presente|ausente|absent|negativ[eoa]?|positiv[eoa]?)?", re.I)


def norma(t):
    return " " + re.sub(r"\s+", " ", re.sub(r"[^\w.,%+<>=]+", " ", t.lower())).strip() + " "


def dentro(x, ab):
    x = norma(x).strip(" .,")
    return bool(x) and re.search(rf"(?<![\w.]){re.escape(x)}(?!\w|\.\d)", ab) is not None


def uno(a):
    pm, dis, datos = a
    r = ET.parse(os.path.join(RAIZ, "data", "xml", pm + ".xml")).getroot()
    am = next((e for e in r.iter() if loc(e) == "article-meta"), r)
    abs_ = [e for e in am if loc(e) == "abstract" and e.get("abstract-type") not in ("graphical", "teaser", "key-points")]
    tx = " ".join(t for e in abs_ for t in e.itertext())
    tit = next((" ".join(e.itertext()) for e in am.iter() if loc(e) == "article-title"), "")
    ab = norma(tit + " " + tx)
    lo = hi = 0
    por = []
    for k, val, niv, cita in datos:
        s = dentro(cita, ab)
        h = s or (not SOSO.fullmatch(val.strip()) and dentro(val, ab)) or (len(niv) > 2 and dentro(niv, ab)) or any(dentro(x, ab) for x in re.findall(r"\d+[.,]\d+|\d\d+", val))
        lo, hi = lo + s, hi + h
        por.append((k, s, h))
    return dis, len(tx) > 80, len(datos), lo, hi, por


def main():
    import corpus, unificar as U
    tar, corr = [], c.Counter()
    for d in corpus.leer():
        if d["diseno"] != "casos":
            continue
        l = [(U.dato(v)["variable"], v["valor"], v["nivel"], v["cita"]) for p in d["extraccion"]["pacientes"] for v in p["datos"] if v["valor"].strip()]
        if l:
            tar.append((d["pmcid"], "casos", l))
    tar = random.Random(7).sample(tar, min(2000, len(tar)))
    with Pool(max(1, (os.cpu_count() or 2) - 3)) as p:
        S = p.map(uno, tar, chunksize=40)
    por = c.defaultdict(lambda: [0, 0, 0])
    for s in S:
        for k, a, b in s[5]:
            for i, x in enumerate((1, a, b)):
                por[k][i] += x
    n = sum(s[2] for s in S)
    out = dict(casos=len(S), con_resumen=sum(s[1] for s in S), datos=n, minimo=sum(s[3] for s in S) / n, maximo=sum(s[4] for s in S) / n,
               variables={k: v for k, v in sorted(por.items(), key=lambda x: -x[1][0])[:40]})
    A = c.Counter()
    with open(os.path.join(RAIZ, "salida", "relaciones", "por_articulo.jsonl"), encoding="utf-8") as f:
        for z in f:
            r = json.loads(z)
            A["articulos"] += 1
            A["con_correlacion"] += bool(r["correlaciones"])
            A["correlaciones"] += len(r["correlaciones"])
            A["con_hr"] += any(x["usar"] and x["medida"] == "hr" for x in r["supervivencia"])
    out["relaciones"] = A
    with open(os.path.join(RAIZ, "config", "variables_finales.csv"), encoding="utf-8-sig") as f:
        out["variables_finales"] = dict(c.Counter(r["tipo"] for r in csv.DictReader(f)))
    json.dump(out, open(os.path.join(RAIZ, "results", "cifras_documento.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False)[:3500])


if __name__ == "__main__":
    main()
