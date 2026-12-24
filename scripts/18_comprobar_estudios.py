# -*- coding: utf-8 -*-
"""¿Devuelve cada artículo sus propias cifras? Se generan 2.000 pacientes por artículo (para quitar el azar) y se comparan con lo publicado.

Rival: el mismo artículo sin relaciones (cada grupo recibe el valor del total). Salida: results/comprobacion_generador.csv.
"""
import collections as c, concurrent.futures as cf, csv, importlib.util, math, os, sys
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
PASO, M, PARTES = 5, 2000, 6                                  # uno de cada cinco artículos


def km(t, e, q):
    """Supervivencia de Kaplan-Meier en el mes q."""
    o = np.argsort(t)
    t, e = t[o], e[o]
    k = t <= q
    return float(np.prod(1 - e[k] / (len(t) - np.arange(len(t))[k])))


def cox(x, t, e):
    """log HR de una variable."""
    o = np.argsort(-t)
    x, e, b = x[o], e[o] == 1, 0.0
    for _ in range(12):
        w = np.exp(b * x)
        s0, s1, s2 = np.cumsum(w), np.cumsum(w * x), np.cumsum(w * x * x)
        i = (s2 / s0 - (s1 / s0) ** 2)[e].sum()
        if i < 1e-6:
            return None
        b += max(-1, min(1, (x - s1 / s0)[e].sum() / i))
    return b if abs(b) < 6 else None


def parte(k):
    import corpus, generador as V
    s = importlib.util.spec_from_file_location("s17", os.path.join(RAIZ, "scripts", "17_generar_estudios.py"))
    G17 = importlib.util.module_from_spec(s)
    s.loader.exec_module(G17)
    P, L, o = V._carga("16_relaciones_por_articulo"), set(G17.lista()), []
    D = [d for d in corpus.leer() if d["diseno"] == "estudios"][::PASO][k::PARTES]
    for d in D:
        p = P.articulo(d, L)
        a = V.Articulo(d, p, L)
        if not a.n or a.n < 2:
            continue
        g = np.random.default_rng(7)
        col, G = a.generar(M, g)
        for v, b in a.cat.items():
            y = col.get(v + "_grupo", col.get(v))
            if y is None or y.dtype != object:
                continue
            for niv, w in b.items():
                hay = np.array([niv in str(z).split("; ") or str(z) == (niv or "sí") for z in y])
                for x, q in w.items():
                    if x in G and G[x].sum() >= 60:
                        o.append(("categoría en grupo" if x != "total" else "categoría en total", d["pmcid"], v, x, q, hay[G[x]].mean(), w.get("total", "")))
        for v, w in a.numericas.items():
            for x, q in w.items():
                if x in G and G[x].sum() >= 60 and v in col:
                    z = np.median(col[v][G[x]]) if q[2] is not None or True else 0
                    o.append(("número en grupo" if x != "total" else "número en total", d["pmcid"], v, x, q[0], z, w["total"][0] if "total" in w else ""))
        if "os_meses" in col:
            T, _ = a.objetivos()
            t, e = col["os_meses"], col["os_evento"]
            for x, r in T.items():
                for mes, q in r.items():
                    if x in G and G[x].sum() >= 60 and (t[G[x]] >= mes).sum() >= 20:
                        z = [abs(b - mes) < .1 * mes and c_ for b, c_ in T.get("total", {}).items()]
                        o.append(("supervivencia en grupo" if x != "total" else "supervivencia en total", d["pmcid"], f"mes {mes:g}", x, q, km(t[G[x]], e[G[x]], mes), next((y for y in z if y), "")))
            l = [r for r in p["supervivencia"] if r["usar"] and r["medida"] == "hr" and r["desenlace"].strip() == "os" and r["variable"] in col and r["grupo"] in G and r["categoria"] and r["referencia"]]
            for r in ([r for r in l if r["ajustado"] == "ajustado"] or l):
                y = col[r["variable"]]
                if y.dtype != object:
                    continue
                i, j = a._es(r["variable"], y, r["categoria"]) & G[r["grupo"]], a._es(r["variable"], y, r["referencia"]) & G[r["grupo"]]
                if min(i.sum(), j.sum()) >= 60 and not (i & j).any() and min(e[i].sum(), e[j].sum()) >= 15:
                    b = cox(i[i | j] * 1.0, t[i | j], e[i | j])
                    if b is not None:
                        o.append(("log HR", d["pmcid"], r["variable"], f"{r['categoria']} / {r['referencia']}"[:60], r["log"], b, 0.0))
    return o


def main():
    import corpus
    corpus.leer()
    with cf.ProcessPoolExecutor(PARTES) as ex:
        o = [x for q in ex.map(parte, range(PARTES)) for x in q]
    with open(os.path.join(RAIZ, "results", "comprobacion_generador.csv"), "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([("tipo", "pmcid", "variable", "grupo", "publicado", "generado", "sin_relaciones")] + o)
    print(len({x[1] for x in o}), "artículos")
    for t in sorted({x[0] for x in o}):
        l = [x for x in o if x[0] == t]
        y, z = np.array([x[4] for x in l], float), np.array([x[5] for x in l], float)
        if t.startswith("número"):
            z, y = z / np.where(y == 0, 1, y), np.ones(len(y))
        r = [(abs(x[5] - x[4]), abs(float(x[6]) - x[4])) for x in l if x[6] != ""]
        r = [(a / abs(x[4] or 1), b / abs(x[4] or 1)) for (a, b), x in zip(r, [x for x in l if x[6] != ""])] if t.startswith("número") else r
        d = np.abs(y - z)
        print(f"{t:24s} n={len(l):6d} | diferencia mediana {np.median(d):.3f}, p90 {np.percentile(d, 90):.3f}" + (f" | correlación {np.corrcoef(y, z)[0, 1]:.3f}" if not t.startswith("número") else "")
              + (f" | con relaciones {np.mean([a for a, _ in r]):.3f} frente a {np.mean([b for _, b in r]):.3f} sin ellas (n={len(r)})" if "grupo" in t or "HR" in t else ""))
    for t in ("categoría en grupo", "categoría en total", "número en grupo", "supervivencia en total", "supervivencia en grupo", "log HR"):
        m = sorted((x for x in o if x[0] == t), key=lambda x: -abs(x[5] - x[4]) / (abs(x[4]) + .1 if t.startswith("n") else 1))
        print(t, [(x[1], x[2], x[3][:24], round(x[4], 2), round(float(x[5]), 2)) for x in m[:3] + m[len(m) // 20:len(m) // 20 + 4]])


if __name__ == "__main__":
    main()
