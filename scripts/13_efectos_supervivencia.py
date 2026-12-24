# -*- coding: utf-8 -*-
"""Une los HR publicados en contrastes comunes («margen positivo frente a negativo») y los combina entre estudios.

Reglas: un valor por estudio y contraste; los estudios sobre el mismo registro (SEER, NCDB) cuentan como uno solo porque
repiten pacientes; ajustados y crudos por separado; un 20 % de los artículos se reserva y solo sirve para comprobar.
Salidas: salida/relaciones/hr.csv (valor a valor), results/efectos_supervivencia.csv (combinado), results/validacion_efectos.csv.
"""
import collections as c, csv, math, os, re, sys
import numpy as np
from scipy import stats
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import corpus, niveles as N, unificar as U                       # noqa: E402,E401

DES = [("os", r"^os$|overall surv|^mortalidad|supervivencia global|^muerte$|all-cause"), ("dss", r"^dss$|^css$|^css|cancer[- ]specific|disease[- ]specific|sarcoma-specific"),
       ("pfs", r"^pfs$|progression[- ]free"), ("dfs_rfs", r"^dfs_rfs$|^dfs$|^rfs$|^efs$|relapse[- ]free|disease[- ]free|event[- ]free"),
       ("lrfs", r"^lrfs$|^lrfs|^lfs$|^recaida_local$|local (?:recurr|control|relapse)"), ("dmfs", r"^dmfs$|^mfs$|metasta(?:sis|tic)[- ]free|^metastasis_distancia$")]
DES = [(k, re.compile(p, re.I)) for k, p in DES]
SI_NO = {"metastasis_sincronicas": "metastasis_al_diagnostico", "invasion_vascular": "invasion_vascular", "tabaquismo": "tabaquismo", "metastasis_ganglionares": "ganglios_afectados",
         "rotura_tumoral": "rotura_tumoral", "fractura_patologica": "fractura_patologica", "recaida_local": "recaida_local", "diabetes": "diabetes", "ulceracion": "ulceracion",
         "invasion_perineural": "invasion_perineural", "multifocalidad": "multifocalidad", "metastasis_hepaticas": "metastasis_hepaticas", "metastasis_pulmonares": "metastasis_pulmonares",
         "metastasis_oseas": "metastasis_oseas", "sarcoma_radioinducido": "sarcoma_radioinducido", "estado_vih": "vih"}
TRAT = {"recibe_radioterapia": "radioterapia", "recibe_quimioterapia": "quimioterapia", "recibe_cirugia": "cirugia"}
NUMERICAS = {v: v for v in ("imc nlr plr ldh ki67_pct indice_mitotico hemoglobina albumina pcr plaquetas suvmax volumen_tumoral_cm3 linfocitos neutrofilos leucocitos fosfatasa_alcalina tmb lmr "
             "indice_charlson numero_lesiones necrosis_basal_pct ano_diagnostico tumor_viable_pct margen_minimo_mm tlg perdida_sanguinea creatinina").split()}
for _v in ("grupo_edad", "edad_diagnostico", "edad_otro_momento"):
    NUMERICAS[_v] = "edad"
for _v in ("tamano_cm", "tamano_radiologico_cm", "tamano_patologico_cm"):
    NUMERICAS[_v] = "tamano"
ORDINAL = {"grado_fnclcc": "grado", "grado_otro": "grado", "estadio_ajcc": "estadio", "estadio_otro": "estadio", "estadio_t": "T", "t_clinico": "T", "ecog_basal": "ECOG", "estadio_n": "N", "n_clinico": "N"}


def contraste(v, cat, ref, medida=""):
    """-> (contraste, signo) con el sentido siempre igual; None si no se reconoce sin suponer."""
    cat, ref = cat.strip(), ref.strip()
    if v == "sexo":
        a, b = N.sexo(cat), N.sexo(ref) if ref else None
        return ("sexo: hombre / mujer", 1 if a == "hombre" else -1) if a and (b and b != a or not ref) else None
    if v in SI_NO or v in TRAT:
        f, n = (lambda t: N.tratado(t, TRAT[v]), TRAT[v]) if v in TRAT else (N.si_no, SI_NO[v])
        if v == "metastasis_sincronicas":
            f = lambda t: N.si_no(t) or {"metastasico": "si", "localizado": "no"}.get(N.extension(t))     # noqa: E731
        a, b = f(cat), f(ref) if ref else None
        if not a or ref and (not b or a == b):
            return None
        return f"{n}: sí / no", 1 if a == "si" else -1
    if v == "margenes":
        a, b = N.margen(cat), N.margen(ref) if ref else None
        if ref and not b or not a or a == b or not ref and a == "negativo":
            return None
        if a == "negativo" or a == "positivo" and b == "r2":
            r = contraste(v, ref, cat)
            return r and (r[0], -r[1])
        return (f"margen: {a} / {b or 'negativo'}", 1)
    if v == "necrosis_postratamiento" or v == "tipo_cirugia":
        f, n = (N.respuesta, "respuesta histologica: mala / buena") if v[0] == "n" else (N.amputacion, "cirugia: amputacion / conservar miembro")
        a, b = f(cat), f(ref)
        return (n, 1 if a in ("mala", "si") else -1) if a and b and a != b else None
    if v == "profundidad":
        g = lambda t: "p" if re.search(r"deep|profund", t, re.I) and not re.search(r"superf", t, re.I) else "s" if re.search(r"superf", t, re.I) and not re.search(r"deep|profund", t, re.I) else None  # noqa: E731
        a, b = g(cat), g(ref) if ref else None
        return ("profundidad: profundo / superficial", 1 if a == "p" else -1) if a and (b and a != b or not ref) else None
    if v == "extension_diagnostico" or v == "estadio_otro" and N.extension(cat):
        a, b = N.extension(cat), N.extension(ref)
        o = ["localizado", "regional", "metastasico"]
        if not a or not b or a == b:
            return None
        s = 1 if o.index(a) > o.index(b) else -1
        return f"extension: {a if s > 0 else b} / {b if s > 0 else a}", s
    if v in ORDINAL:
        n = ORDINAL[v]
        a, b = ((N.grado if n == "grado" else N.orden)(x) if x else None for x in (cat, ref))
        if a is None or b is None or a == b:
            return None
        s = 1 if a > b else -1
        a, b = max(a, b), min(a, b)
        if n == "ECOG":
            return "ECOG: peor / mejor", s
        if n == "N":
            return "N: afectado / N0" if b == 0 else None, s
        if n == "grado":
            return ("grado: alto (3) / bajo (1)" if a >= 3 and b <= 1.5 else "grado: 3 / 2" if a >= 3 else "grado: 2 / 1"), s
        return (f"{n}: {a:g} / {b:g}" if a == int(a) and b == int(b) else f"{n}: 3-4 / 1-2" if a >= 3 and b <= 2 else f"{n}: mayor / menor"), s
    if v == "raza":
        a, b = N.raza(cat), N.raza(ref)
        if not a or not b or a == b:
            return None
        return (f"raza: {a} / blanca", 1) if b == "blanca" else (f"raza: {b} / blanca", -1) if a == "blanca" else None
    if v == "localizacion_principal":
        a, b = N.localizacion(cat), N.localizacion(ref)
        if re.search("axial", cat, re.I) and re.search("appendic|extrem", ref, re.I):
            return "localizacion: axial / extremidad", 1
        if re.search("axial", ref, re.I) and re.search("appendic|extrem", cat, re.I):
            return "localizacion: axial / extremidad", -1
        e = lambda x: x and x.startswith("extremidad")     # noqa: E731
        if not a or not b or a == b:
            return None
        if e(a) and e(b):
            return ("localizacion: inferior / superior", 1 if "inferior" in a else -1) if "extremidad" not in (a, b) else None
        return (f"localizacion: {a} / extremidad", 1) if e(b) else (f"localizacion: {b} / extremidad", -1) if e(a) else None
    if v == "histologia_definitiva":
        a, b = N.histologia(cat), N.histologia(ref)
        return (f"histologia: {min(a, b)} / {max(a, b)}", 1 if a < b else -1) if a and b and a != b else None
    if v in NUMERICAS:
        n = NUMERICAS[v]
        m = N.mayor(cat, ref)
        if m:
            return f"{n}: mayor / menor", m
        if n in ("edad", "tamano") and not ref:
            k = 1.0 if re.fullmatch(r"(?:per|por|each|cada)?[- ]*(?:1[- ]?)?(?:unit|year|año|cm)?s?(?:[- ]?(?:increase|increment|incremento|older))?", cat, re.I) and cat else \
                10.0 if re.search(r"(?:\b10\b.*(?:year|año)|decade|década)", cat, re.I) and not N.intervalo(cat) else None
            if k:
                return f"{n}: por {'año' if n == 'edad' else 'cm'}", k
    return None


def con_cita(v, x):
    """Si la categoría quedó vacía, se busca «A vs. B» en la fila citada; edad sin categorías es por año si la cifra es de ese orden."""
    r = contraste(v, x["categoria"], x["referencia"])
    if r or x["categoria"].strip() or x["referencia"].strip():
        return r
    fila = x["cita"].split("|")[0]
    m = re.search(r"([^(|,:]+?)\s*(?:\bvs?\.?\s|versus)\s*([^)|,:]+)", fila)
    if m:
        return contraste(v, m.group(1), m.group(2))
    h = N.num(x["valor"])
    if NUMERICAS.get(v) == "edad" and h and .93 < h < 1.08 and not re.search(r"[<>≤≥]|\d\s*[-–]\s*\d+ (?:y|a)", fila):
        return "edad: por año", 1.0
    return None


def efecto(x):
    """-> (log HR, error estándar) si la cifra, el IC y la p son coherentes entre sí; si no, el motivo."""
    h = N.num(x["valor"])
    if not h or h <= 0:
        return "sin cifra"
    v = [float(y.replace(",", ".").replace("·", ".")) for y in re.findall(N.NUM, x["ic95"].replace(",0", ".0") if x["ic95"].count(",") == 2 and "." not in x["ic95"] else x["ic95"])]
    if len(v) >= 2 and v[-2] == 95:
        v = v[:-2]
    if len(v) == 3 and v[0] == 95:
        v = v[1:]
    if len(v) == 2 and 0 < v[0] < v[1]:
        lo, hi = map(math.log, v)
        se, y = (hi - lo) / 3.92, math.log(h)
        if not lo - .02 <= y <= hi + .02 or abs(y - (lo + hi) / 2) > .35 * (hi - lo) + .02:
            return "cifra fuera de su IC"
        return (y, se) if .003 < se < 1.6 else "IC demasiado ancho o estrecho"
    p = N.num(x["p"]) if x["p"] and not re.search("[<>≤≥]|ns", x["p"], re.I) else None
    if p and .0005 < p < .95 and abs(math.log(h)) > .02:
        se = abs(math.log(h)) / stats.norm.isf(p / 2)
        return (math.log(h), se) if .003 < se < 1.6 else "IC demasiado ancho o estrecho"
    return "sin IC ni p utilizables"


def combinar(y, s):
    """Efectos aleatorios: DerSimonian-Laird con intervalo de Hartung-Knapp y de predicción."""
    y, w = np.array(y), 1 / np.array(s) ** 2
    k = len(y)
    m = (w * y).sum() / w.sum()
    q = (w * (y - m) ** 2).sum()
    t2 = max(0, (q - k + 1) / (w.sum() - (w ** 2).sum() / w.sum())) if k > 1 else 0
    w = 1 / (np.array(s) ** 2 + t2)
    m, se = (w * y).sum() / w.sum(), math.sqrt(1 / w.sum())
    if k > 2:
        se *= math.sqrt(max(1, (w * (y - m) ** 2).sum() / (k - 1)))
    t, tp = (stats.t.ppf(.975, k - 1), stats.t.ppf(.975, k - 2)) if k > 2 else (1.96, 4.0)
    return dict(m=m, se=se, lo=m - t * se, hi=m + t * se, tau=math.sqrt(t2), plo=m - tp * math.sqrt(t2 + se ** 2), phi=m + tp * math.sqrt(t2 + se ** 2),
                i2=max(0, 1 - (k - 1) / q) * 100 if k > 1 and q > 0 else 0)


def por_estudio(filas):
    """Un valor por unidad independiente (artículo, o registro entero)."""
    g = c.defaultdict(list)
    for r in filas:
        g[r["unidad"]].append(r)
    o = []
    for u, l in g.items():
        if u in ("SEER", "NCDB"):                             # mismo registro: la mediana, no la suma
            o.append((u, float(np.median([r["y"] for r in l])), float(np.median([r["se"] for r in l]))))
        else:                                                # varias categorías o modelos del mismo estudio
            t = [r for r in l if r["grupo"] == "total"] or l
            w = np.array([1 / r["se"] ** 2 for r in t])
            o.append((u, float((w * [r["y"] for r in t]).sum() / w.sum()), float(np.sqrt((w * [r["se"] ** 2 for r in t]).sum() / w.sum()))))
    return o


def leer():
    filas, mot = [], c.Counter()
    for d in corpus.leer():
        if d["diseno"] != "estudios":
            continue
        reg = N.registro(d)
        for x in d["extraccion"]["efectos"]:
            des = next((k for k, p in DES if p.search(x["desenlace"].strip())), None)
            if not des:
                mot["otro desenlace"] += 1
                continue
            if x["medida"] not in ("hr", "rr"):
                mot["solo p" if x["medida"] == "otro" else "OR o beta"] += 1
                continue
            v = U.unir(x["variable"])[0]
            r = con_cita(v, x)
            if not r or not r[0]:
                mot["categoría sin reconocer o sin contraste común"] += 1
                continue
            e = efecto(x)
            if isinstance(e, str):
                mot[e] += 1
                continue
            k = r[1]
            y, se = (e[0] * k, e[1]) if abs(k) == 1 else (e[0] / k, e[1] / k)
            if "por " in r[0] and abs(y) > .4 or abs(y) > 4:
                mot["valor imposible"] += 1
                continue
            mot["usado"] += 1
            filas.append(dict(pmcid=d["pmcid"], unidad=reg or d["pmcid"], tumor=d["extraccion"]["grupo_tumoral"], reservado=int(not reg and N.reservado(d["pmcid"])), desenlace=des, variable=v,
                              contraste=r[0], ajustado=x["ajustado"], grupo=x["grupo"], y=y, se=se, valor=x["valor"], ic95=x["ic95"], categoria=x["categoria"], referencia=x["referencia"], cita=x["cita"][:200]))
    return filas, mot


def guardar(ruta, filas):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, filas[0])
        w.writeheader()
        w.writerows(filas)


def main():
    filas, mot = leer()
    print("lectura:", mot.most_common())
    guardar(os.path.join(RAIZ, "salida", "relaciones", "hr.csv"), filas)
    B = c.defaultdict(list)
    for r in filas:
        for t in ("todos", r["tumor"]):
            B[r["desenlace"], r["contraste"], "ajustado" if r["ajustado"] == "ajustado" else "crudo", t].append(r)
    res, val, e = [], [], lambda x: round(math.exp(x), 3)
    for (d, k, a, t), l in sorted(B.items()):
        o = por_estudio([r for r in l if not r["reservado"]])
        if len(o) < 3:
            continue
        m = combinar([x[1] for x in o], [x[2] for x in o])
        res.append(dict(desenlace=d, contraste=k, analisis=a, tumor=t, estudios=len(o), hr=e(m["m"]), ic_bajo=e(m["lo"]), ic_alto=e(m["hi"]), prediccion_baja=e(m["plo"]), prediccion_alta=e(m["phi"]),
                        tau=round(m["tau"], 3), i2=round(m["i2"]), con_registro=int(any(x[0] in ("SEER", "NCDB") for x in o))))
        if t == "todos":
            for u, y, s in por_estudio([r for r in l if r["reservado"]]):
                sd = math.sqrt(m["tau"] ** 2 + m["se"] ** 2 + s ** 2)
                val.append(dict(desenlace=d, contraste=k, analisis=a, estudio=u, observado=round(y, 4), se=round(s, 4), previsto=round(m["m"], 4), sd=round(sd, 4), estudios=len(o)))
    guardar(os.path.join(RAIZ, "results", "efectos_supervivencia.csv"), res)
    guardar(os.path.join(RAIZ, "results", "validacion_efectos.csv"), val)
    print(len(filas), "HR usados de", len({r["pmcid"] for r in filas}), "estudios |", len(res), "efectos combinados |", len({(r["desenlace"], r["contraste"]) for r in res}), "contrastes")
    y, p, sd, s = (np.array([v[k] for v in val]) for k in ("observado", "previsto", "sd", "se"))
    f = (np.abs(p) > .1) & (np.abs(y) > 1.96 * s)
    w = 1 / s ** 2
    print(f"reservados: {len(val)} valores de {len({v['estudio'] for v in val})} estudios | dentro del intervalo del 95 %: {np.mean(np.abs(y - p) < 1.96 * sd):.1%}"
          f" | mismo sentido cuando el efecto es claro: {np.mean(np.sign(y[f]) == np.sign(p[f])):.1%} ({f.sum()})"
          f" | error medio {np.average(np.abs(y - p), weights=np.minimum(w, 50)):.3f} frente a {np.average(np.abs(y), weights=np.minimum(w, 50)):.3f} sin relaciones")


if __name__ == "__main__":
    main()
