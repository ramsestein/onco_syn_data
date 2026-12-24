# -*- coding: utf-8 -*-
"""Relaciones propias de cada artículo: lo que usará su generador. Nunca se mezcla un artículo con otro.

Por artículo se guarda, tal como lo publica (grupos, categorías y referencias suyas):
  cruces            variable × grupo de sus tablas, con los valores de cada grupo
  supervivencia     HR/OR/RR suyos sobre un desenlace (de cada comparación se marca uno: el ajustado si lo hay)
  curvas            supervivencia de cada grupo, cuando da dos grupos o más
  correlaciones     coeficientes con cifra
  pacientes         filas de pacientes descritos uno a uno (relación conjunta real)
  sin_magnitud      dice que hay (o no hay) relación, pero sin cifra: se anota y no se inventa
Salidas: salida/relaciones/por_articulo.jsonl, results/relaciones_por_articulo.xlsx.
"""
import collections as c, csv, importlib.util, json, math, os, re, sys
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import corpus, niveles as N, unificar as U                 # noqa: E402,E401
_s = importlib.util.spec_from_file_location("efectos", os.path.join(RAIZ, "scripts", "13_efectos_supervivencia.py"))
M = importlib.util.module_from_spec(_s)
_s.loader.exec_module(M)
COEF = re.compile(r"spearman|pearson|kendall|correla|\brho\b|\bphi\b|cram[eé]r|\btau\b", re.I)


def entero(t):
    x = N.num(re.sub(r"(?<=\d),(?=\d{3}\b)", "", t or ""))
    return int(x) if x is not None and x == int(x) and x >= 0 else None


def coeficiente(r):
    """Coeficiente entre -1 y 1; None si no lo es (p. ej. un 2,89 mal copiado)."""
    if not COEF.search(r["prueba"]):
        return None
    m = re.search(r"[-−–]?\s*\d*[.,·]\d+|[-−–]?\s*[01]\b", r["valor"])
    if not m or "%" in r["valor"]:
        return None
    x = float(re.sub(r"\s", "", m.group()).replace("−", "-").replace("–", "-").replace(",", ".").replace("·", "."))
    return x if -1 <= x <= 1 else None


def articulo(d, lista):
    e = d["extraccion"]
    G = {g["id"]: dict(descripcion=g["descripcion"], n=entero(g["n"]), parte_de=g["parte_de"]) for g in e["grupos"]}
    uno = {k for k, g in G.items() if g["n"] == 1 and k != "total"}
    o = dict(pmcid=d["pmcid"], titulo=d["titulo"], registro=N.registro(d) or "", n=entero(e["n_total"]) or (G.get("total") or {}).get("n"), tumor=e["grupo_tumoral"], histologias=e["histologias"], grupos=G,
             cruces=[], supervivencia=[], curvas=[], correlaciones=[], pacientes={}, sin_magnitud=[])
    con_datos = set()
    for v in e["datos"]:
        x = U.dato(v)
        k = x["variable"]
        w = {y["grupo"]: y["valor"] for y in v["valores"] if y["grupo"] in G and y["valor"].strip()}
        if k not in lista or not w:
            continue
        con_datos.add(k)
        for g in uno & set(w):
            o["pacientes"].setdefault(g, []).append([k, x["nivel"], w[g], v["unidad"], v["momento"]])
        w = {g: y for g, y in w.items() if g not in uno}
        if len(set(w) - {"total"}) >= 2 or len(w) == 2 and "total" in w:      # un grupo y el total: el resto sale por diferencia
            o["cruces"].append(dict(variable=k, nivel=x["nivel"], formato=v["formato"], unidad=v["unidad"], momento=v["momento"], valores=w, p=v["p"]))
    mejor = {}
    for x in e["efectos"]:
        k = U.unir(x["variable"])[0]
        if k not in lista:
            continue
        r = {q: x[q] for q in ("categoria", "referencia", "grupo", "desenlace", "medida", "valor", "ic95", "p", "ajustado", "covariables")}
        f = M.efecto(x) if x["medida"] in ("hr", "or", "rr") else "sin cifra"
        if isinstance(f, str):
            h = N.num(x["valor"]) if x["medida"] in ("hr", "or", "rr") else None
            o["sin_magnitud"].append(dict(tipo="supervivencia", variable=k, motivo=f, valor_dudoso=h, **r))
            continue
        r.update(variable=k, log=round(f[0], 4), se=round(f[1], 4), con_datos=k in con_datos, usar=False)
        o["supervivencia"].append(r)
        c_ = (k, x["categoria"].lower().strip(), x["referencia"].lower().strip(), x["grupo"], x["desenlace"].lower().strip(), x["medida"])
        if c_ not in mejor or x["ajustado"] == "ajustado" and mejor[c_]["ajustado"] != "ajustado":
            mejor[c_] = r
    for r in mejor.values():
        r["usar"] = True
    s = c.defaultdict(dict)
    for x in e["supervivencia"]:
        if x["grupo"] in G and x["grupo"] not in uno and x["valor"].strip() and x["desenlace"] != "seguimiento":
            s[x["desenlace"], x["formato"], x["tiempo"], x["unidad"], x["origen_tiempo"]].setdefault(x["grupo"], x["valor"])
    o["curvas"] = [dict(zip(("desenlace", "formato", "tiempo", "unidad", "origen"), k), valores=w) for k, w in s.items() if len(set(w) - {"total"}) >= 2]
    for x in e["relaciones"]:
        a, b = U.unir(x["variable_a"])[0], U.unir(x["variable_b"])[0]
        if a not in lista or b not in lista or a == b:
            continue
        k = coeficiente(x)
        r = dict(a=a, b=b, grupo=x["grupo"], prueba=x["prueba"], valor=x["valor"], p=x["p"])
        o["correlaciones"].append(dict(r, coef=k, con_datos=a in con_datos and b in con_datos)) if k is not None else o["sin_magnitud"].append(dict(tipo="asociacion", **r))
    if len(o["pacientes"]) < 5:
        o["pacientes"] = {}
    o["con_datos"] = sorted(con_datos)
    return o


def resumen(o):
    hr = [r for r in o["supervivencia"] if r["usar"]]
    return dict(pmcid=o["pmcid"], titulo=o["titulo"], tumor=o["tumor"], registro=o["registro"], n=o["n"] or "", variables=len(o["con_datos"]), grupos=len([g for g in o["grupos"] if g != "total"]) if not o["pacientes"] else "",
                variables_cruzadas=len({r["variable"] for r in o["cruces"]}), efectos_supervivencia=len(hr), curvas_por_grupo=len(o["curvas"]), correlaciones=len(o["correlaciones"]), pacientes_uno_a_uno=len(o["pacientes"]), solo_p=len(o["sin_magnitud"]))


def main():
    with open(os.path.join(RAIZ, "config", "variables_finales.csv"), encoding="utf-8-sig") as f:
        lista = {r["variable"] for r in csv.DictReader(f)}
    A = [articulo(d, lista) for d in corpus.leer() if d["diseno"] == "estudios"]
    with open(os.path.join(RAIZ, "salida", "relaciones", "por_articulo.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for o in A:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    R = [resumen(o) for o in A]
    t = lambda k: (sum(r[k] > 0 for r in R), sum(r[k] for r in R))     # noqa: E731
    print(len(A), "artículos |", {k: t(k) for k in ("variables", "variables_cruzadas", "efectos_supervivencia", "curvas_por_grupo", "correlaciones", "pacientes_uno_a_uno", "solo_p")}, "(artículos, total)")
    ras, sup = [r["variables_cruzadas"] > 0 or r["correlaciones"] > 0 or r["pacientes_uno_a_uno"] > 0 for r in R], [r["efectos_supervivencia"] > 0 or r["curvas_por_grupo"] > 0 for r in R]
    for r, a, b in zip(R, ras, sup):
        r["relaciones_propias"] = "entre variables y con supervivencia" if a and b else "entre variables" if a else "con supervivencia" if b else "ninguna: solo valores sueltos" if r["variables"] else "sin datos utilizables"
    k = c.Counter(r["relaciones_propias"] for r in R)
    n = c.Counter()
    for r in R:
        n[r["relaciones_propias"]] += min(r["n"] or 0, 2000)
    print({x: (y, f"{y / len(R):.0%}", f"{n[x] / sum(n.values()):.0%} de los pacientes (máx. 2.000 por artículo)") for x, y in k.most_common()})
    hr = [r for o in A for r in o["supervivencia"] if r["usar"]]
    print("HR/OR/RR propios:", len(hr), "| de variables con datos en el mismo artículo:", sum(r["con_datos"] for r in hr), "| con categoría y referencia:", sum(bool(r["categoria"] and r["referencia"]) for r in hr))
    # ¿cuánto se apartaría cada artículo de lo suyo si se usara la relación global?
    with open(os.path.join(RAIZ, "results", "efectos_supervivencia.csv"), encoding="utf-8-sig") as f:
        E = {(r["desenlace"], r["contraste"], r["analisis"]): r for r in csv.DictReader(f) if r["tumor"] == "todos" and int(r["estudios"]) >= 5}
    with open(os.path.join(RAIZ, "salida", "relaciones", "hr.csv"), encoding="utf-8-sig") as f:
        h = [(float(r["y"]), float(r["se"]), math.log(float(E[q]["hr"]))) for r in csv.DictReader(f) for q in [(r["desenlace"], r["contraste"], "ajustado" if r["ajustado"] == "ajustado" else "crudo")] if q in E]
    y, s, g = map(np.array, zip(*h))
    print(f"frente a la global: {len(y)} HR | sentido contrario {np.mean(np.sign(y) != np.sign(g)):.0%} | la global cae fuera del IC del artículo {np.mean(np.abs(y - g) > 1.96 * s):.0%}")
    wb = Workbook()
    wb.remove(wb.active)
    R.sort(key=lambda r: -(r["variables_cruzadas"] + r["efectos_supervivencia"]))
    det = [[o["pmcid"], r["variable"], r["categoria"], r["referencia"], (o["grupos"].get(r["grupo"]) or {}).get("descripcion", r["grupo"]), r["desenlace"], r["medida"], r["valor"], r["ic95"], r["ajustado"], "sí" if r["con_datos"] else "no"] for o in A for r in o["supervivencia"] if r["usar"]]
    cor = [[o["pmcid"], r["a"], r["b"], (o["grupos"].get(r["grupo"]) or {}).get("descripcion", r["grupo"]), r["prueba"], r["coef"], r["p"], "sí" if r["con_datos"] else "no"] for o in A for r in o["correlaciones"]]
    limpio = lambda x: re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", x) if isinstance(x, str) else x     # noqa: E731
    for nom, cab, fil in (("Artículos", [x.replace("_", " ") for x in R[0]], [list(r.values()) for r in R]), ("Efectos por artículo", ["pmcid", "variable", "categoría", "referencia", "grupo", "desenlace", "medida", "valor", "ic95", "ajustado", "variable con datos en el artículo"], det),
                          ("Correlaciones por artículo", ["pmcid", "variable a", "variable b", "grupo", "prueba", "coeficiente", "p", "variables con datos en el artículo"], cor)):
        w = wb.create_sheet(nom)
        for r in [cab] + fil:
            w.append([limpio(x) for x in r])
            for q in w[w.max_row] if any(isinstance(x, str) and x.startswith("=") for x in r) else ():
                q.data_type = "s" if isinstance(q.value, str) else q.data_type
        for q in w[1]:
            q.font, q.fill, q.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78"), Alignment(wrap_text=True, vertical="center")
        for i in range(1, len(cab) + 1):
            w.column_dimensions[get_column_letter(i)].width = min(45, max(12, max(len(str(r[i - 1])) for r in fil[:500]) + 2))
        w.freeze_panes, w.auto_filter.ref = "B2", w.dimensions
    wb.save(os.path.join(RAIZ, "results", "relaciones_por_articulo.xlsx"))


if __name__ == "__main__":
    main()
