# -*- coding: utf-8 -*-
"""Relaciones entre características del paciente y perfil de cada histología.

Tres fuentes, siempre separadas: tablas cruzadas de los estudios, pacientes sueltos de los estudios (grupos de n=1) y casos clínicos.
Los pacientes sueltos se comparan dentro de cada histología, para no confundir una relación con una mezcla de tumores.
Salidas: salida/relaciones/pacientes.csv, cruces.csv; results/relaciones_pares.csv, results/perfil_histologia.csv, results/validacion_pares.csv.
"""
import collections as c, importlib.util, math, os, re, sys
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import corpus, niveles as N, unificar as U                 # noqa: E402,E401
_s = importlib.util.spec_from_file_location("efectos", os.path.join(RAIZ, "scripts", "13_efectos_supervivencia.py"))
M = importlib.util.module_from_spec(_s)
_s.loader.exec_module(M)

EDAD, TAM = ("edad_diagnostico", "edad_otro_momento", "grupo_edad"), ("tamano_cm", "tamano_radiologico_cm", "tamano_patologico_cm")
BIN = {"metastasis_sincronicas": "metastasis_al_diagnostico", "recaida_local": "recaida_local", "metastasis_distancia": "metastasis_posterior", "metastasis_ganglionares": "ganglios_afectados",
       "invasion_vascular": "invasion_vascular", "rt_previa": "rt_previa", "tabaquismo": "tabaquismo", "multifocalidad": "multifocalidad", "rotura_tumoral": "rotura_tumoral",
       "neoplasia_previa": "neoplasia_previa", "fractura_patologica": "fractura_patologica", "recaida": "recaida"}
TRAT = {"recibe_radioterapia": "radioterapia", "recibe_quimioterapia": "quimioterapia", "recibe_cirugia": "cirugia"}


def corte(t, x):
    i = N.intervalo(t)
    return None if not i else 1 if i[0] >= x else 0 if i[1] <= x else None


def rasgo(v, t):
    """(rasgo, 1/0) de una variable y su categoría; None si no se reconoce."""
    t = (t or "").strip()
    if not t:
        return None
    si = lambda x: None if x is None else int(x == "si")     # noqa: E731
    if v == "sexo":
        n, r = "hombre", {"hombre": 1, "mujer": 0}.get(N.sexo(t))
    elif v == "margenes":
        n, r = "margen_positivo", {"positivo": 1, "r2": 1, "negativo": 0}.get(N.margen(t))
    elif v in ("grado_fnclcc", "grado_otro"):
        g = N.grado(t)
        n, r = "grado_3", None if g is None else 1 if g >= 3 else 0 if g <= 2 else None
    elif v == "profundidad":
        n, r = "profundo", None if re.search(r"deep|profund|subfasc", t, re.I) and re.search("superf", t, re.I) else 1 if re.search(r"deep|profund|subfasc", t, re.I) else 0 if re.search("superf|subcut", t, re.I) else None
    elif v in ("extension_diagnostico",):
        n, r = "metastasis_al_diagnostico", {"metastasico": 1, "localizado": 0}.get(N.extension(t))
    elif v == "localizacion_principal":
        x = N.localizacion(t)
        n, r = "extremidad", None if x is None else int(x.startswith("extremidad"))
    elif v in EDAD:
        n, r = "edad_60_o_mas", corte(t, 60)
    elif v in TAM:
        n, r = "tamano_mas_5cm", corte(t, 5)
    elif v == "ecog_basal":
        x = N.orden(t)
        n, r = "ecog_2_o_mas", None if x is None else 1 if x >= 2 else 0 if x <= 1 else None
    elif v == "necrosis_postratamiento":
        n, r = "respuesta_histologica_mala", {"mala": 1, "buena": 0}.get(N.respuesta(t))
    elif v in TRAT:
        n, r = TRAT[v], si(N.tratado(t, TRAT[v]))
    elif v in BIN:
        n, r = BIN[v], si(N.si_no(t))
    else:
        return None
    return None if r is None else (n, r)


GRUPO = [("sexo", r"^(?:sexo )?(?:(?:fe)?males?|men|women|hombres?|mujer(?:es)?|masculino|femenino)(?: patients)?$"), ("margenes", r"\bR[012]\b|marg[ie]n"), ("grado_otro", r"grad[eo]|\bG[123]\b"),
         ("profundidad", r"^(?:deep|superficial)|profund|superficial"), ("metastasis_sincronicas", r"metast[áa]\w* al diagn|metasta\w+ (?:disease )?at (?:diagnosis|presentation)|^m[01]$|sin met[áa]stasis al diagn|^met(?:astas[ei]s)? at pres|stage IV al diagn|^non-?metastatic"),
         ("extension_diagnostico", r"^(?:locali[sz]ed|metastatic|enfermedad (?:localizada|metast))"), ("recibe_radioterapia", r"radiother|radioterap|radiation|\brt\b"), ("recibe_quimioterapia", r"chemo|quimio"),
         ("localizacion_principal", r"extremi|trunk|tronco|retroper|head and neck|limb"), ("tamano_cm", r"\bcm\b"), ("grupo_edad", r"years|años|\bage\b|edad"), ("recaida_local", r"local recurrence|reca[íi]da local|recurrencia local|^(?:no |non-?)?LR$|^locally recurrent$"),
         ("necrosis_postratamiento", r"(?:good|poor) respon|necrosis")]
GRUPO = [(v, re.compile(p, re.I)) for v, p in GRUPO]


def rasgo_grupo(t):
    """Qué rasgo define un grupo («margen R1»). Solo si la descripción habla de una única característica."""
    if len(t) > 70 or re.search(r"\+|\by\b|\band\b|\bcon\b.*\bsin\b|,|;|tratad|treated", t, re.I):
        return None
    v = [k for k, p in GRUPO if p.search(t)]
    if "metastasis_sincronicas" in v and "extension_diagnostico" in v:
        v.remove("extension_diagnostico")
    if len(v) != 1:
        return None
    v = v[0]
    s = re.sub(r"\b(?:sexo|margen(?:es)?|margins?|tama[ñn]o(?: tumoral)?|size|tumor|edad|age|fnclcc|patients?|pacientes|resecci[óo]n|resection|recaída local|recurrencia local|local recurrence)\b:?", " ", t, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    if v == "recaida_local":
        s = "no" if re.search(r"\b(?:no|sin|without)\b", t, re.I) else "yes"
    elif v == "metastasis_sincronicas":
        s = "no" if re.search(r"\b(?:no|sin|without|non)\b|^m0", t, re.I) else "yes"
    elif v in TRAT and re.search(r"\byes\b|\bs[íi]\b|^(?:con|with)\b", t, re.I):
        s = "yes"
    elif v in TRAT and re.search(r"\bno\b|\bsin\b|without", t, re.I):
        s = "no"
    return rasgo(v, s)


def entero(t):
    x = N.num(re.sub(r"(?<=\d),(?=\d{3}\b)", "", t or ""))
    return int(x) if x is not None and x == int(x) and x >= 0 else None


def cuenta(t, formato, n):
    x = N.num(re.sub(r"(?<=\d),(?=\d{3}\b)", "", t or ""))
    if x is None:
        return None
    if formato == "pct" or "%" in t and not re.search(r"\(", t):
        x = x * n / 100 if n and 0 <= x <= 100 else None
    return x if x is not None and (not n or x <= n + .5) else None


def centro(t, formato):
    """Media o mediana de un valor numérico."""
    return N.num(t) if formato in ("media", "mediana", "media_de", "media_rango", "mediana_riq", "mediana_rango") else None


def meses_a_anos(v, u, cita=""):
    if v is None:
        return None
    u = (u or "").lower()
    return v / 12 if re.search(r"month|mes", u) else v / 365 if re.search(r"day|d[íi]a", u) else v / 52 if re.search("week|seman", u) else v


def a_cm(v, u):
    return None if v is None or re.search(r"[23³²]|%", u or "") else v / 10 if re.search(r"\bmm\b", u or "") else v


def paciente(datos):
    """Rasgos de una persona a partir de sus [(variable, nivel, valor, unidad, momento)]."""
    r, h = {}, None
    for v, niv, val, u, mom in datos:
        if v == "histologia_definitiva":
            h = h or N.histologia(val) or N.histologia(niv)
            continue
        if v in EDAD[:2] and "edad" not in r:
            x = meses_a_anos(N.num(val), u)
            if x is not None and 0 <= x <= 105:
                r["edad"], r["edad_60_o_mas"] = round(x, 2), int(x >= 60)
            continue
        if v in TAM and mom != "seguimiento":
            x = [a_cm(float(y.replace(",", ".")), u) for y in re.findall(N.NUM, val or "")][:3]
            x = [y for y in x if y]
            if x and max(x) <= 60 and ("tamano" not in r):
                r["tamano"], r["tamano_mas_5cm"] = max(x), int(max(x) > 5)
            continue
        if v == "localizacion_principal" and "zona" not in r:
            z = N.localizacion(val) or N.localizacion(niv)
            if z:
                r["zona"], r["extremidad"] = z, int(z.startswith("extremidad"))
            continue
        x = rasgo(v, val) or (rasgo(v, niv) if N.si_no(val or "") != "no" else None)
        if x and (x[0] not in r or x[1] > r[x[0]] and v in TRAT):   # un tratamiento recibido en cualquier momento cuenta
            r[x[0]] = x[1]
    return r, h


def leer():
    pac, cru, per = [], [], []
    for d in corpus.leer():
        e, p = d["extraccion"], d["pmcid"]
        una = [N.histologia(x) for x in e["histologias"]]
        una = una[0] if len(una) == 1 else None
        res = int(N.reservado(p))
        if d["diseno"] == "casos":
            for x in e["pacientes"]:
                r, h = paciente([(U.unir(v["variable"])[0], v["nivel"], v["valor"], v["unidad"], v["momento"]) for v in x["datos"]])
                if x["desenlace"]["estado_vital"] != "no_consta":
                    r["fallecido"] = int(x["desenlace"]["estado_vital"] != "vivo")
                pac.append(dict(fuente="casos", pmcid=p, reservado=res, histologia=h or una, **r))
            continue
        reg = N.registro(d)
        G = {g["id"]: g for g in e["grupos"]}
        n = {k: entero(g["n"]) for k, g in G.items()}
        uno = {k for k in G if n[k] == 1 and k != "total"}
        suelto = c.defaultdict(list)
        T = c.defaultdict(lambda: c.defaultdict(dict))        # rasgo -> grupo -> {1: n, 0: n}
        for v in e["datos"]:
            o = U.unir(v["variable"])[0]
            x = rasgo(o, v["nivel"])
            loc = N.localizacion(v["nivel"]) if o == "localizacion_principal" and v["nivel"] else None
            for w in v["valores"]:
                g = w["grupo"]
                if g not in G:
                    continue
                if g in uno:
                    val = w["valor"]
                    marca = v["formato"] in ("n", "n_pct", "pct") and v["nivel"] and re.match(r"1\b|100|\+|yes|x$", val.strip(), re.I)
                    suelto[g].append((o, v["nivel"], v["nivel"] if marca and o not in EDAD + TAM else val, v["unidad"], v["momento"]))
                    continue
                if x and v["formato"] in ("n", "pct", "n_pct"):
                    k = cuenta(w["valor"], v["formato"], n[g])
                    if k is not None:
                        T[x[0]][g][x[1]] = T[x[0]][g].get(x[1], 0) + k
                elif o in EDAD[:2] + TAM:
                    k = centro(w["valor"], v["formato"])
                    k = meses_a_anos(k, v["unidad"]) if o in EDAD else a_cm(k, v["unidad"])
                    if k is not None and 0 < k < (100 if o in EDAD else 35):          # una media de más de 35 cm son mm sin unidad
                        h = una if g == "total" else N.histologia(G[g]["descripcion"]) if n[g] and n[g] >= 5 else None
                        if h and n[g] and n[g] >= 5:
                            per.append(dict(pmcid=p, unidad=reg or p, reservado=res, histologia=h, rasgo="edad" if o in EDAD else "tamano", n=n[g], valor=k))
                if loc and v["formato"] in ("n", "pct", "n_pct"):
                    h = una if g == "total" else N.histologia(G[g]["descripcion"])
                    k = cuenta(w["valor"], v["formato"], n[g])
                    if h and k is not None and n[g] and n[g] >= 5:
                        per.append(dict(pmcid=p, unidad=reg or p, reservado=res, histologia=h, rasgo="zona: " + loc, n=n[g], valor=k))
        for g, l in suelto.items():
            r, h = paciente(l)
            pac.append(dict(fuente="estudios", pmcid=p, reservado=res, histologia=h or N.histologia(G[g]["descripcion"]) or una, **r))
        dg = {k: rasgo_grupo(g["descripcion"]) for k, g in G.items() if k not in uno and k != "total"}
        for a, q in T.items():
            for g, z in q.items():                           # si solo se da el «sí», el resto del grupo es «no» (salvo en cortes numéricos)
                if set(z) == {1} and n[g] and a not in ("grado_3", "tamano_mas_5cm", "edad_60_o_mas", "extremidad", "margen_positivo", "profundo"):
                    z[0] = max(0, n[g] - z[1])
                h = una if g == "total" else N.histologia(G[g]["descripcion"])
                if h and set(z) == {0, 1} and z[0] + z[1] >= 5:
                    per.append(dict(pmcid=p, unidad=reg or p, reservado=res, histologia=h, rasgo=a, n=round(z[0] + z[1]), valor=z[1]))
            por = c.defaultdict(lambda: c.defaultdict(lambda: [0, 0]))
            for g, z in q.items():
                if dg.get(g) and dg[g][0] != a and set(z) == {0, 1}:
                    por[dg[g][0]][dg[g][1]][0] += z[0]
                    por[dg[g][0]][dg[g][1]][1] += z[1]
            for b, w in por.items():
                if set(w) == {0, 1}:
                    t = np.array([w[1][1], w[1][0], w[0][1], w[0][0]], float)
                    if t.sum() >= 15 and min(t[0] + t[1], t[2] + t[3], t[0] + t[2], t[1] + t[3]) >= 3:
                        t += .5
                        s = -1 if a > b else 1
                        cru.append(dict(pmcid=p, unidad=reg or p, grupo="total", reservado=int(res and not reg), a=min(a, b), b=max(a, b), y=math.log(t[0] * t[3] / t[1] / t[2]), se=math.sqrt((1 / t).sum()), n=round(t.sum() - 2), orden=s))
    return pac, cru, per


def mh(filas, a, b):
    """Razón de odds de Mantel-Haenszel dentro de cada histología, con error de Robins-Breslow-Greenland."""
    S = c.defaultdict(lambda: np.zeros((2, 2)))
    for r in filas:
        if r.get(a) is not None and r.get(b) is not None and r["histologia"]:
            S[r["histologia"]][r[a], r[b]] += 1
    R = Q = x1 = x2 = x3 = 0
    n = 0
    for t in S.values():
        k = t.sum()
        if k < 4:
            continue
        r, s, p, q = t[1, 1] * t[0, 0] / k, t[1, 0] * t[0, 1] / k, (t[1, 1] + t[0, 0]) / k, (t[1, 0] + t[0, 1]) / k
        R, Q, n = R + r, Q + s, n + k
        x1, x2, x3 = x1 + p * r, x2 + p * s + q * r, x3 + q * s
    if min(R, Q) <= 0 or n < 40:
        return None
    return math.log(R / Q), math.sqrt(x1 / (2 * R * R) + x2 / (2 * R * Q) + x3 / (2 * Q * Q)), int(n)


def main():
    pac, cru, per = leer()
    cab = ["fuente", "pmcid", "reservado", "histologia"]
    rasgos = sorted({k for r in pac for k in r} - set(cab))
    M.guardar(os.path.join(RAIZ, "salida", "relaciones", "pacientes.csv"), [{k: r.get(k) if r.get(k) is not None else "" for k in cab + rasgos} for r in pac])
    M.guardar(os.path.join(RAIZ, "salida", "relaciones", "cruces.csv"), cru)
    print("pacientes sueltos", c.Counter(r["fuente"] for r in pac), "| con histología", sum(bool(r["histologia"]) for r in pac), "| tablas cruzadas", len(cru), "de", len({r["pmcid"] for r in cru}), "estudios")
    binarios = [k for k in rasgos if k not in ("edad", "tamano", "zona")]
    C = c.defaultdict(list)
    for r in cru:
        C[r["a"], r["b"]].append(r)
    res, val = [], []
    for i, a in enumerate(binarios):
        for b in binarios[i + 1:]:
            f = dict(rasgo_a=a, rasgo_b=b)
            o = M.por_estudio([r for r in C[a, b] if not r["reservado"]])
            m = M.combinar([x[1] for x in o], [x[2] for x in o]) if len(o) >= 2 else None
            f.update(estudios=len(o), or_estudios=round(math.exp(m["m"]), 2) if m else "", ic_bajo=round(math.exp(m["lo"]), 2) if m else "", ic_alto=round(math.exp(m["hi"]), 2) if m else "", i2=round(m["i2"]) if m else "")
            for t in ("estudios", "casos"):
                x = mh([r for r in pac if r["fuente"] == t and not r["reservado"]], a, b)
                f.update({f"pacientes_{t}": x[2] if x else 0, f"or_pacientes_{t}": round(math.exp(x[0]), 2) if x else "", f"ic_{t}": f"{math.exp(x[0] - 1.96 * x[1]):.2f}-{math.exp(x[0] + 1.96 * x[1]):.2f}" if x else ""})
                y = mh([r for r in pac if r["fuente"] == t and r["reservado"]], a, b)
                if x and y:
                    val.append(dict(fuente="pacientes_" + t, a=a, b=b, observado=round(y[0], 3), se=round(y[1], 3), previsto=round(x[0], 3), se_previsto=round(x[1], 3)))
            if m:
                for u, y, s in M.por_estudio([r for r in C[a, b] if r["reservado"]]):
                    val.append(dict(fuente="tablas", a=a, b=b, observado=round(y, 3), se=round(s, 3), previsto=round(m["m"], 3), se_previsto=round(math.hypot(m["se"], m["tau"]), 3)))
            if m or f["pacientes_estudios"] or f["pacientes_casos"]:
                res.append(f)
    res.sort(key=lambda r: (-r["estudios"], -r["pacientes_estudios"]))
    M.guardar(os.path.join(RAIZ, "results", "relaciones_pares.csv"), res)
    M.guardar(os.path.join(RAIZ, "results", "validacion_pares.csv"), val)
    M.guardar(os.path.join(RAIZ, "salida", "relaciones", "perfil_grupos.csv"), per)
    P = c.defaultdict(list)
    for r in per:
        if not r["reservado"]:
            P[r["histologia"], r["rasgo"]].append(r)
    fil = []
    for (h, k), l in sorted(P.items()):
        u = {}
        for r in l:                                          # un grupo por estudio: el mayor
            if r["unidad"] not in u or r["n"] > u[r["unidad"]]["n"]:
                u[r["unidad"]] = r
        w = np.array([min(r["n"], 300) for r in u.values()], float)
        num = k in ("edad", "tamano")
        x = np.array([r["valor"] if num else r["valor"] / r["n"] for r in u.values()])
        q = [r for r in pac if r["histologia"] == h and r["fuente"] == "casos" and not r["reservado"] and (r.get("zona") if k.startswith("zona") else r.get(k)) is not None]
        z = [int(r["zona"] == k[6:]) if k.startswith("zona") else r[k] for r in q]
        fil.append(dict(histologia=h, rasgo=k, estudios=len(u), pacientes=int(sum(r["n"] for r in u.values())), valor=round(float((w * x).sum() / w.sum()), 3), entre_estudios=round(float(np.sqrt((w * (x - (w * x).sum() / w.sum()) ** 2).sum() / w.sum())), 3),
                        casos=len(z), valor_casos=round(float(np.median(z) if num else np.mean(z)), 3) if z else ""))
    M.guardar(os.path.join(RAIZ, "results", "perfil_histologia.csv"), fil)
    print(len(res), "pares |", sum(r["estudios"] >= 3 for r in res), "con ≥3 estudios | perfil:", len({r["histologia"] for r in fil}), "histologías,", len(fil), "datos")
    for t in ("tablas", "pacientes_estudios", "pacientes_casos"):
        v = [x for x in val if x["fuente"] == t]
        if v:
            y, s, q, sp = (np.array([x[k] for x in v]) for k in ("observado", "se", "previsto", "se_previsto"))
            f, w = np.abs(y) > 1.96 * s, np.minimum(1 / s ** 2, 25)
            print(f"  reserva {t}: {len(v)} | en intervalo {np.mean(np.abs(y - q) < 1.96 * np.hypot(s, sp)):.0%} | mismo sentido {np.mean(np.sign(y[f]) == np.sign(q[f])):.0%} ({f.sum()}) | error {np.average(np.abs(y - q), weights=w):.2f} frente a {np.average(np.abs(y), weights=w):.2f} sin relación")


if __name__ == "__main__":
    main()
