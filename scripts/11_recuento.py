# -*- coding: utf-8 -*-
"""Artículos distintos por variable, para la purga (mínimo 20). No borra nada: solo cuenta.

Salida: results/recuento_variables.csv. Los nombres se unen con src/unificar.py. Cuenta como artículo el que da al menos un dato de la variable.
"""
import collections as c, csv, glob, json, os, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import formato as F                                        # noqa: E402
import unificar as U                                       # noqa: E402
CORTE = 20                                                 # decidido el 24-dic-2026 (antes 67)
of, nuevas = F.canonicas(), U.tabla()[1]
A = c.defaultdict(lambda: c.defaultdict(set))
eti, ap, tot = c.defaultdict(c.Counter), c.Counter(), c.Counter()
ori, oe = c.defaultdict(set), c.defaultdict(c.Counter)     # lo mismo con los nombres sin unir
dud, fir = c.defaultdict(set), c.defaultdict(set)         # artículos por uniones dudosas y por el resto
for f in glob.glob(os.path.join(RAIZ, "salida", "extraccion", F.VERSION, "deepseek-flash-low", "PMC*.json")):
    if "fallo" in f:
        continue
    with open(f, encoding="utf-8") as g:
        d = json.load(g)
    e, k, p = d["extraccion"], d["diseno"], d["pmcid"]
    tot[k] += 1
    if not e["aplicable"]:
        continue
    ap[k] += 1
    for v in (e["datos"] if k == "estudios" else [v for x in e["pacientes"] for v in x["datos"]]):
        v = U.dato(v)
        n = v["variable"]
        ori[v["variable_original"]].add(p)
        oe[v["variable_original"]][v["etiqueta"][:60]] += 1
        if U.unir(v["variable_original"])[3] == "dudosa":
            dud[n].add(p)
        else:
            fir[n].add(p)
        A[n][k].add(p)
        eti[n][v["etiqueta"][:60]] += 1
    for s in e.get("supervivencia", []):
        A["supervivencia: " + s["desenlace"]][k].add(p)
    for x in e.get("efectos", []):
        A[U.unir(x["variable"])[0]]["efectos"].add(p)
    if k == "casos" and any(x["desenlace"]["estado_vital"] != "no_consta" for x in e["pacientes"]):
        A["supervivencia: estado vital del caso"][k].add(p)
filas = []
for n, b in A.items():
    t = len(b["estudios"] | b["casos"])
    filas.append(dict(variable=n, tipo="desenlace" if ":" in n else "diccionario" if n in of else "nueva" if n in nuevas else "fuera_del_diccionario", articulos=t,
                      estudios=len(b["estudios"]), casos=len(b["casos"]), estudios_con_efecto=len(b["efectos"]),
                      pasa_corte="si" if t >= CORTE else "no", solo_por_dudosas=len(dud[n] - fir[n]),
                      definicion=of.get(n) or nuevas.get(n, ""),
                      ejemplos=" | ".join(x for x, _ in eti[n].most_common(3))))
filas.sort(key=lambda r: -r["articulos"])
with open(os.path.join(RAIZ, "results", "recuento_variables.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, filas[0])
    w.writeheader()
    w.writerows(filas)
with open(os.path.join(RAIZ, "salida", "corpus", "recuento_sin_unir.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["variable", "articulos", "ejemplos"])
    w.writerows([n, len(q), " | ".join(x for x, _ in oe[n].most_common(3))] for n, q in sorted(ori.items(), key=lambda x: -len(x[1])))
print("extraídos", dict(tot), "| con pacientes de sarcoma", dict(ap))
print(c.Counter((r["tipo"], r["pasa_corte"]) for r in filas if r["articulos"]))
print("diccionario sin un solo artículo:", sorted(set(of) - {r["variable"] for r in filas if r["articulos"]}))
print("desenlaces:", [(r["variable"], r["articulos"]) for r in filas if r["tipo"] == "desenlace"])
print("con el mínimo solo en estudios:", sum(r["estudios"] >= CORTE and r["tipo"] == "diccionario" for r in filas))
