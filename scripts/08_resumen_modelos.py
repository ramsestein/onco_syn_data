# -*- coding: utf-8 -*-
"""Tabla de todos los modelos probados en una tanda: cantidad, omisiones, avisos y coste proyectado al corpus.

"Cifras de tabla" mide omisiones: de las cifras de 3+ caracteres en las tablas de los estudios, cuántas recoge.
"Apoyo" = de los datos con cifras de un modelo, cuántos da también (mismo tipo y cifras) al menos otro PROVEEDOR/modelo.
No es acierto: varios modelos pueden equivocarse igual. El acierto lo mide la revisión clínica.
"""
import argparse, collections, csv, json, os, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import articulo as A                                       # noqa: E402
import comprobar as C                                      # noqa: E402
import formato as F                                        # noqa: E402
# $/M: entrada, salida, lectura de caché, escritura de caché, descuento por lotes; dic-2026, DeepSeek fuera de hora punta
P = {"claude-opus-5-6": (4, 20, .2, 5, .5), "claude-sonnet-5-6": (2, 10, .1, 2.5, .5), "claude-haiku-5-5": (.1, .5, .01, .125, .5),
     "deepseek-flash": (.15, .6, .003, 0, 1), "deepseek-flash-low": (.15, .6, .003, 0, 1),
     "gpt-6-luna": (.1, .5, .01, .125, .5)}
N = {"casos": 8359, "estudios": 5112}


def familia(m):
    return m.removesuffix("-low")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tanda", default="1")
    ap.add_argument("--version", default=F.VERSION)
    a = ap.parse_args()
    with open(os.path.join(RAIZ, "config", "muestra_revision.csv"), encoding="utf-8") as f:
        M = [r for r in csv.DictReader(f) if r["tanda"] == a.tanda]
    base = os.path.join(RAIZ, "salida", "extraccion", a.version)
    O, T, out = {}, {}, {}
    for r in M:
        art = A.leer(os.path.join(RAIZ, "data", "xml", r["pmcid"] + ".xml"))
        T[r["pmcid"]] = {n for t in art["tablas"] for f in t["filas"] for x in f[1:] for n in C.NUM.findall(C.norma(x)) if len(n) >= 3}
        for m in P:
            p = os.path.join(base, m, r["pmcid"] + ".json")
            if os.path.exists(p):
                o = json.load(open(p, encoding="utf-8"))
                O[m, r["pmcid"]] = (o, C.filas(o, A.texto(art)) if o["extraccion"]["aplicable"] else [])
    SIN, OF = F.sinonimos(), set(F.canonicas())
    k = lambda f: (f["tipo"], tuple(sorted(C.NUM.findall(C.norma(f["valor"])))))                     # noqa: E731
    for m, (pe, ps, pl, pw, lote) in P.items():
        ps_ = [r for r in M if (m, r["pmcid"]) in O]
        if not ps_:
            continue
        c, cost = collections.Counter(), collections.defaultdict(list)
        for r in ps_:
            o, fs = O[m, r["pmcid"]]
            u = o["uso"]
            cost[r["diseno"]].append((u["entrada"] * pe + u["salida"] * ps + u["cache_lectura"] * pl + u["cache_escritura"] * pw) / 1e6)
            otros = {k(f) for (mm, p), (_, g) in O.items() if p == r["pmcid"] and familia(mm) != familia(m) for f in g}
            con = [f for f in fs if k(f)[1]]
            c["datos"] += len(fs)
            c["datos_" + r["diseno"]] += len(fs)
            c["superv_efectos_estudios"] += sum(f["tipo"] in ("Supervivencia", "Efecto") for f in fs if r["diseno"] == "estudios")
            c["cita_o_cifra_no_encontrada"] += sum("ausente" in f["aviso"] or "no aparece" in f["aviso"] for f in fs)
            c["cita_corta"] += sum("no contiene" in f["aviso"] for f in fs)
            c["con_cifra"] += len(con)
            va = [f["variable"] for f in fs if f["tipo"] in ("Dato", "Efecto")]
            c["variables"] += len(va)
            c["var_oficial"] += sum(SIN.get(v, v) in OF for v in va)
            c["apoyo"] += sum(k(f) in otros for f in con)
            c["salida"] += u["salida"]
            if r["diseno"] == "estudios" and o["extraccion"]["aplicable"] and fs:
                nums = {n for f in fs for n in C.NUM.findall(C.norma(f["valor"] + " " + f["detalle"]))}
                c["celdas_ok"] += len(T[r["pmcid"]] & nums)
            if r["diseno"] == "estudios":
                c["celdas"] += len(T[r["pmcid"]])
        x = {d: sum(v) / len(v) for d, v in cost.items()}
        total = sum(N[d] * x[d] for d in N if d in x) * lote
        out[m] = {"articulos": len(ps_), **c, "nombre_oficial_pct": round(100 * c["var_oficial"] / max(1, c["variables"]), 1), "cobertura_tablas_pct": round(100 * c["celdas_ok"] / max(1, c["celdas"]), 1),
                  "apoyo_pct": round(100 * c["apoyo"] / max(1, c["con_cifra"]), 1), "coste_tanda": round(sum(map(sum, cost.values())), 3),
                  "coste_corpus": round(total)}
        print(m, out[m])
    json.dump(out, open(os.path.join(RAIZ, "results", f"resumen_modelos_{a.version}_tanda{a.tanda}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
