# -*- coding: utf-8 -*-
"""Repaso del fichero generado: recuentos, valores imposibles y relaciones conocidas mirando el conjunto."""
import collections as c, csv, gzip, os, sys
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R, ll, ids, H, N = c.Counter(), c.Counter(), set(), c.defaultdict(list), c.Counter()
F = c.defaultdict(lambda: c.defaultdict(list))
with gzip.open(os.path.join(RAIZ, "salida", "dataset", sys.argv[1] if len(sys.argv) > 1 else "estudios.csv.gz"), "rt", encoding="utf-8", newline="") as f:
    r = csv.reader(f)
    cab = next(r)
    I = {k: i for i, k in enumerate(cab)}
    for x in r:
        R["filas"] += 1
        ids.add(x[0])
        for i in [i for i, v in enumerate(x) if v]:
            ll[cab[i]] += 1
        e = x[I["edad_diagnostico"]] or x[I["edad_otro_momento"]]
        try:
            e = float(e) if e else None
        except ValueError:
            R["edad no numérica"], e = R["edad no numérica"] + 1, None
        R["edad imposible"] += e is not None and not 0 <= e <= 105
        t, d = x[I["os_meses"]], x[I["os_evento"]]
        R["tiempo sin evento"] += bool(t) != bool(d)
        R["tiempo imposible"] += bool(t) and not 0 <= float(t) <= 660
        s, h, l = x[I["sexo_norm"]], x[I["histologia_norm"]], x[I["localizacion_norm"]]
        R["hombre con sarcoma uterino"] += s == "hombre" and (h in ("estroma_endometrial", "adenosarcoma") or "uter" in l)
        z = x[I["histologia_relacionada"]][:2]
        R["histología " + (z or "sin dato")] += 1
        if not h:
            N[x[I["histologia_definitiva"]][:45]] += 1
        H[h].append((z == "sí", e if e is not None else np.nan, {"hombre": 1, "mujer": 0}.get(s, np.nan)))
print(dict(R), "| ids repetidos", R["filas"] - len(ids), "| variables con datos", len(ll))
print("relleno:", {k: f"{ll[k] / R['filas']:.0%}" for k in ("sexo", "sexo_norm", "histologia_definitiva", "histologia_norm", "localizacion_principal", "localizacion_norm", "edad_diagnostico", "edad_otro_momento", "grupo_edad", "tamano_cm", "grado_otro", "grado_fnclcc", "margenes", "os_meses")})
print("mediana de variables por fila", sum(ll.values()) / R["filas"] - 10)
for h, l in sorted(H.items(), key=lambda q: -len(q[1]))[:22]:
    a = np.array(l, float)
    m = lambda q, f: f(q[~np.isnan(q)]) if (~np.isnan(q)).any() else float("nan")     # noqa: E731
    k = a[:, 0] == 1
    print(f"  {h or '(sin reconocer)':32s} {len(l):6d} | ligada: edad {m(a[k, 1], np.median):5.1f} hombres {m(a[k, 2], np.mean):.2f} | sin ligar: edad {m(a[~k, 1], np.median):5.1f} hombres {m(a[~k, 2], np.mean):.2f}")
print("sin reconocer:", N.most_common(70))
