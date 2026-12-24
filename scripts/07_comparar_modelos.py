# -*- coding: utf-8 -*-
"""Compara dos extracciones de la misma tanda, sin dar por buena ninguna de las dos.

Un dato es "el mismo" si coinciden artículo, tipo y las cifras del valor (con multiplicidad). Sobre los emparejados se
mira si coinciden el grupo (por su n) y el nombre de la variable. Los que solo da un modelo pueden ser aciertos u
omisiones: lo decide la revisión, no este script.

Salida: results/comparacion_modelos.json y la lista de discrepancias en salida/revision/discrepancias.csv
"""
import argparse, collections, csv, json, os, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import articulo as A                                       # noqa: E402
import comprobar as C                                      # noqa: E402
import formato as F                                        # noqa: E402


def clave(f):
    return f["tipo"], tuple(sorted(C.NUM.findall(C.norma(f["valor"]))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="claude-opus-5-6")
    ap.add_argument("--b", default="claude-haiku-5-5")
    ap.add_argument("--tanda", default="1")
    a = ap.parse_args()
    with open(os.path.join(RAIZ, "config", "muestra_revision.csv"), encoding="utf-8") as f:
        M = [r for r in csv.DictReader(f) if r["tanda"] == a.tanda]
    R, disc, tot = [], [], collections.Counter()
    for m in M:
        o = {}
        for k, mod in (("a", a.a), ("b", a.b)):
            p = os.path.join(RAIZ, "salida", "extraccion", F.VERSION, mod, m["pmcid"] + ".json")
            o[k] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
        if not all(o.values()):
            R.append({"pmcid": m["pmcid"], "falta": [k for k in o if not o[k]]})
            continue
        doc = A.texto(A.leer(os.path.join(RAIZ, "data", "xml", m["pmcid"] + ".xml")))
        fs = {k: C.filas(o[k], doc) if o[k]["extraccion"]["aplicable"] else [] for k in o}
        bolsa = collections.defaultdict(list)
        num = {k: [f for f in fs[k] if clave(f)[1]] for k in fs}
        for f in num["b"]:
            bolsa[clave(f)].append(f)
        par = []
        for f in num["a"]:
            c = bolsa.get(clave(f))
            if c:                                          # el candidato más parecido: misma variable, si la hay
                c.sort(key=lambda x: (x["variable"] != f["variable"], x["cita"] != f["cita"]))
                par.append((f, c.pop(0)))
            else:
                disc.append(dict(f, pmcid=m["pmcid"], solo=a.a))
        solo_b = [f for c in bolsa.values() for f in c]
        disc += [dict(f, pmcid=m["pmcid"], solo=a.b) for f in solo_b]
        n = lambda s: s.rsplit("(n=", 1)[-1] if "(n=" in s else s                                     # noqa: E731
        r = {"pmcid": m["pmcid"], "diseno": m["diseno"], "aplicable": [o[k]["extraccion"]["aplicable"] for k in "ab"],
             "tumor": [o[k]["extraccion"]["grupo_tumoral"] for k in "ab"], "datos": [len(fs[k]) for k in "ab"],
             "avisos": [sum(bool(f["aviso"]) for f in fs[k]) for k in "ab"], "numericos": [len(num[k]) for k in "ab"],
             "emparejados": len(par), "misma_variable": sum(x["variable"] == y["variable"] for x, y in par),
             "mismo_grupo": sum(n(x["grupo"]) == n(y["grupo"]) for x, y in par), "solo_a": len(num["a"]) - len(par), "solo_b": len(solo_b)}
        R.append(r)
        for k in ("emparejados", "misma_variable", "mismo_grupo", "solo_a", "solo_b"):
            tot[k] += r[k]
        for i, k in enumerate("ab"):
            tot["datos_" + k] += r["datos"][i]
            tot["avisos_" + k] += r["avisos"][i]
        print(r["pmcid"], m["diseno"][:5], *(f"{k}={r[k]}" for k in ("aplicable", "tumor", "datos", "avisos", "emparejados", "solo_a", "solo_b", "misma_variable", "mismo_grupo")))
    print(dict(tot))
    json.dump({"a": a.a, "b": a.b, "version": F.VERSION, "total": tot, "articulos": R},
              open(os.path.join(RAIZ, "results", "comparacion_modelos.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(RAIZ, "salida", "revision"), exist_ok=True)
    with open(os.path.join(RAIZ, "salida", "revision", "discrepancias.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, ["pmcid", "solo", "tipo", "variable", "valor", "grupo", "detalle", "ubicacion", "cita", "aviso"])
        w.writeheader()
        w.writerows(disc)


if __name__ == "__main__":
    main()
