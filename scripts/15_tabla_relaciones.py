# -*- coding: utf-8 -*-
"""Relaciones medias de todos los artículos: SOLO para comprobar el resultado, nunca para generar (cada artículo usa las suyas, script 16).

Se ejecuta después de 13 y 14. Prepara results/relaciones.xlsx, comprobacion_pares.csv y comprobacion_perfil.csv.
Los pares se encogen hacia «sin relación» según su incertidumbre. En los casos clínicos no se usan tratamientos ni recaídas:
allí un «no» casi solo se escribe cuando viene a cuento, y eso crea relaciones falsas.
"""
import collections as c, csv, importlib.util, math, os, sys
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
_s = importlib.util.spec_from_file_location("efectos", os.path.join(RAIZ, "scripts", "13_efectos_supervivencia.py"))
M = importlib.util.module_from_spec(_s)
_s.loader.exec_module(M)
NO_CASOS = {"radioterapia", "quimioterapia", "cirugia", "recaida_local", "recaida", "metastasis_posterior", "rt_previa", "margen_positivo", "tabaquismo", "fallecido"}
MISMO = [{"recaida", "recaida_local"}, {"recaida", "metastasis_posterior"}]     # una incluye a la otra


def lee(*r):
    with open(os.path.join(RAIZ, *r), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def pares():
    """Une las fuentes de cada par y lo encoge; devuelve la lista y las observaciones reservadas."""
    o = []
    for r in lee("results", "relaciones_pares.csv"):
        a, b = r["rasgo_a"], r["rasgo_b"]
        if {a, b} in MISMO or a == b:
            continue
        f = []
        if r["or_estudios"]:
            lo, hi = float(r["ic_bajo"]), float(r["ic_alto"])
            if lo > 0:
                f.append(("tablas", math.log(float(r["or_estudios"])), (math.log(hi) - math.log(lo)) / 3.92))
        for t in ("estudios", "casos"):
            if r[f"or_pacientes_{t}"] and not (t == "casos" and {a, b} & NO_CASOS):
                lo, hi = map(float, r[f"ic_{t}"].split("-"))
                if lo > 0:
                    f.append((t, math.log(float(r[f"or_pacientes_{t}"])), (math.log(hi) - math.log(lo)) / 3.92))
        if f:
            m = M.combinar([x[1] for x in f], [max(x[2], .05) for x in f])
            o.append(dict(a=a, b=b, y=m["m"], se=m["se"], fuentes="+".join(x[0] for x in f), estudios=int(r["estudios"]), pacientes=int(r["pacientes_estudios"]) + (int(r["pacientes_casos"]) if any(x[0] == "casos" for x in f) else 0)))
    y, s = np.array([x["y"] for x in o]), np.array([x["se"] for x in o])
    t2 = max(.01, float(np.average(y ** 2 - s ** 2, weights=1 / (s ** 2 + .1) ** 2)))
    for x in o:
        k = t2 / (t2 + x["se"] ** 2)
        e = x["y"] * k
        x.update(encogido=e, se_encogido=math.sqrt(k) * x["se"], uso="sí" if abs(e) > 1.96 * math.sqrt(k) * x["se"] and abs(e) > .1 else "no: sin relación clara")
    return o, math.sqrt(t2)


def encoger_perfil(P):
    """Acerca cada perfil a la media de todas las histologías cuando hay pocos estudios o las histologías apenas difieren."""
    g = c.defaultdict(list)
    for r in P:
        g[r["rasgo"]].append((float(r["valor"]), int(r["estudios"]), float(r["entre_estudios"]), r))
    for l in g.values():
        v, k, d = (np.array([x[i] for x in l], float) for i in range(3))
        m = (v * k).sum() / k.sum()
        s2 = (d[k > 2] ** 2 * k[k > 2]).sum() / max(1, (k[k > 2] - 1).sum()) if (k > 2).any() else ((v - m) ** 2 * k).sum() / k.sum()
        b = max(0, ((v - m) ** 2 * k).sum() / k.sum() - s2 * len(k) / k.sum())
        for x in l:
            x[3]["valor_usado"] = round(float(m + (x[0] - m) * (b / (b + s2 / x[1]) if b else 0)), 3)
            x[3]["media_general"] = round(float(m), 3)


CONOCIDAS = [("grado: alto (3) / bajo (1)", "os", 1), ("tamano: mayor / menor", "os", 1), ("margen: positivo / negativo", "os", 1), ("margen: positivo / negativo", "lrfs", 1), ("metastasis_al_diagnostico: sí / no", "os", 1),
             ("profundidad: profundo / superficial", "os", 1), ("edad: mayor / menor", "os", 1), ("edad: por año", "os", 1), ("sexo: hombre / mujer", "os", 1), ("ECOG: peor / mejor", "os", 1), ("respuesta histologica: mala / buena", "os", 1),
             ("estadio: 3-4 / 1-2", "os", 1), ("ganglios_afectados: sí / no", "os", 1), ("cirugia: sí / no", "os", -1), ("radioterapia: sí / no", "lrfs", -1), ("ldh: mayor / menor", "os", 1), ("hemoglobina: mayor / menor", "os", -1),
             ("indice_mitotico: mayor / menor", "os", 1), ("histologia: rms_alveolar / rms_embrionario", "os", 1), ("histologia: lipo_bien_diferenciado / lipo_desdiferenciado", "os", -1)]
PERFIL = [("ewing", "edad", 0, 25), ("osteosarcoma", "edad", 0, 30), ("rms_embrionario", "edad", 0, 15), ("sinovial", "edad", 25, 45), ("angiosarcoma", "edad", 58, 75), ("ups_mfh", "edad", 55, 75), ("gist", "edad", 55, 68), ("leiomiosarcoma", "hombre", 0, .45),
          ("kaposi", "hombre", .55, 1), ("ewing", "hombre", .5, .7), ("lipo_desdiferenciado", "edad", 55, 70), ("condrosarcoma", "edad", 40, 60), ("mixofibrosarcoma", "edad", 58, 75), ("lipo_mixoide", "edad", 40, 55)]


def main():
    ef, P = lee("results", "efectos_supervivencia.csv"), lee("results", "perfil_histologia.csv")
    encoger_perfil(P)
    pr, t = pares()
    hr = [r for r in lee("salida", "relaciones", "hr.csv") if r["reservado"] == "0"]
    for r in hr:
        r["y"], r["se"] = float(r["y"]), float(r["se"])
    G = c.defaultdict(list)
    for r in hr:
        G[r["desenlace"], r["contraste"], "ajustado" if r["ajustado"] == "ajustado" else "crudo"].append(r)
    for r in ef:                                             # sesgo de publicación: ¿los estudios grandes dicen lo mismo?
        r["hr_estudios_grandes"] = ""
        l = G[r["desenlace"], r["contraste"], r["analisis"]]
        if r["tumor"] == "todos" and int(r["estudios"]) >= 10:
            q = sorted(M.por_estudio(l), key=lambda x: x[2])
            q = q[:len(q) // 2]
            r["hr_estudios_grandes"] = round(math.exp(M.combinar([x[1] for x in q], [x[2] for x in q])["m"]), 3)
    com = []
    for k, d, s in CONOCIDAS:
        for a in ("ajustado", "crudo"):
            x = [r for r in ef if (r["contraste"], r["desenlace"], r["analisis"], r["tumor"]) == (k, d, a, "todos")]
            if x:
                x = x[0]
                y, lo, hi = (math.log(float(x[c_])) * s for c_ in ("hr", "ic_bajo", "ic_alto"))
                com.append((f"{k} ({d}, {a})", "HR mayor de 1" if s > 0 else "HR menor de 1", float(x["hr"]), int(x["estudios"]), "sí, claro" if min(lo, hi) > 0 else "sí, pero dudoso" if y > 0 else "NO"))
    for h, k, lo, hi in PERFIL:
        x = [r for r in P if r["histologia"] == h and r["rasgo"] == k]
        if x:
            com.append((f"{h}: {k}", f"entre {lo} y {hi}", float(x[0]["valor"]), int(x[0]["estudios"]), "sí, claro" if lo <= float(x[0]["valor"]) <= hi else "NO"))
    n = c.Counter(x[4] for x in com)
    print("relaciones conocidas:", dict(n), [x for x in com if x[4] == "NO"])
    # perfil por histología en los artículos reservados, frente a usar la media de todos
    prof = {(r["histologia"], r["rasgo"]): (r["valor_usado"], r["media_general"]) for r in P}
    e = c.defaultdict(lambda: [[], []])
    for r in lee("salida", "relaciones", "perfil_grupos.csv"):
        k = (r["histologia"], r["rasgo"])
        if r["reservado"] == "1" and r["unidad"] == r["pmcid"] and k in prof and int(r["n"]) >= 20:
            v = float(r["valor"]) if k[1] in ("edad", "tamano") else float(r["valor"]) / int(r["n"])
            z = "zona" if k[1].startswith("zona") else k[1]
            e[z][0].append(abs(v - prof[k][0]))
            e[z][1].append(abs(v - prof[k][1]))
    vp = [(k, len(a), round(float(np.mean(a)), 3), round(float(np.mean(b)), 3)) for k, (a, b) in sorted(e.items()) if len(a) >= 8]
    print("perfil en reservados (rasgo, n, error con histología, error con la media general):", vp)
    # pares en los reservados
    D = {(x["a"], x["b"]): x for x in pr}
    y, q, w, u = [], [], [], []
    for r in lee("results", "validacion_pares.csv"):
        x = D.get((r["a"], r["b"]))
        if x and not (r["fuente"] == "pacientes_casos" and {r["a"], r["b"]} & NO_CASOS):
            y.append(float(r["observado"])), q.append(x["encogido"]), w.append(min(25, 1 / float(r["se"]) ** 2)), u.append(x["uso"] == "sí")
    y, q, w, u = map(np.array, (y, q, w, u))
    vpar = {n_: (int(m.sum()), round(float(np.average(np.abs(y - q)[m], weights=w[m])), 3), round(float(np.average(np.abs(y)[m], weights=w[m])), 3), round(float(np.mean(np.sign(y[m]) == np.sign(q[m]))), 2)) for n_, m in (("todos", np.ones(len(y), bool)), ("usados", u)) if m.any()}
    print("pares en reservados (n, error, error sin relación, mismo sentido):", vpar, "| dispersión típica", round(t, 2), "| se usan", sum(x["uso"] == "sí" for x in pr), "de", len(pr))
    pr.sort(key=lambda x: (x["uso"] != "sí", -abs(x["encogido"])))
    pf = [dict(rasgo_a=x["a"], rasgo_b=x["b"], or_encogido=round(math.exp(x["encogido"]), 2), ic_bajo=round(math.exp(x["encogido"] - 1.96 * x["se_encogido"]), 2), ic_alto=round(math.exp(x["encogido"] + 1.96 * x["se_encogido"]), 2),
               or_sin_encoger=round(math.exp(x["y"]), 2), fuentes=x["fuentes"], estudios=x["estudios"], pacientes_sueltos=x["pacientes"], relacion_clara=x["uso"]) for x in pr]
    M.guardar(os.path.join(RAIZ, "results", "comprobacion_pares.csv"), pf)
    for x in pf:
        if x["relacion_clara"] == "sí":
            print("  ", *x.values(), sep=" | ")
    M.guardar(os.path.join(RAIZ, "results", "comprobacion_perfil.csv"), P)
    wb = Workbook()
    wb.remove(wb.active)
    s = lambda x: float(x) if isinstance(x, str) and x.replace(".", "", 1).replace("-", "", 1).isdigit() else x     # noqa: E731
    ef.sort(key=lambda r: (r["tumor"] != "todos", r["desenlace"] != "os", -int(r["estudios"])))
    hojas = [("Supervivencia", list(ef[0]), [list(map(s, r.values())) for r in ef]), ("Entre características", list(pf[0]), [list(r.values()) for r in pf]),
             ("Perfil por histología", list(P[0]), [list(map(s, r.values())) for r in P]), ("Relaciones conocidas", ["relación", "lo esperado", "lo obtenido", "estudios", "¿coincide?"], com)]
    for n_, cab, fil in hojas:
        h = wb.create_sheet(n_)
        h.append([x.replace("_", " ") for x in cab])
        for r in fil:
            h.append(list(r))
        for q_ in h[1]:
            q_.font, q_.fill, q_.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78"), Alignment(wrap_text=True, vertical="center")
        for i in range(1, len(cab) + 1):
            h.column_dimensions[get_column_letter(i)].width = min(50, max(12, max(len(str(r[i - 1])) for r in fil) + 2))
        h.freeze_panes, h.auto_filter.ref = "B2", h.dimensions
    wb.save(os.path.join(RAIZ, "results", "relaciones.xlsx"))


if __name__ == "__main__":
    main()
