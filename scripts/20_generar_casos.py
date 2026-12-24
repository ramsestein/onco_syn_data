# -*- coding: utf-8 -*-
"""Filas de casos clínicos: cada paciente publicado y sus variantes. 17.500 filas (5 % del total).

La variante conserva todo lo que define el caso (tumor, localización, alteraciones, tratamiento, desenlace) y solo mueve sus cifras un poco:
edad, tamaños, análisis y tiempos. Las cifras que son una pauta (dosis, ciclos, fracciones, puntuaciones) no se tocan. No toma nada de otros artículos.
Para no hacer reconocible a nadie se quita el centro y de las fechas solo queda el año.
Salida: salida/dataset/casos.csv.gz, unidades_casos.csv y dataset.csv.gz (estudios + casos).
"""
import collections as c, csv, gzip, importlib.util, math, os, re, shutil, sys, zlib
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import corpus, generador as V                               # noqa: E402,E401
_s = importlib.util.spec_from_file_location("s17", os.path.join(RAIZ, "scripts", "17_generar_estudios.py"))
E17 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(E17)
N, U, R, sin_fecha, variante = V.N, V.U, V.R, V.sin_fecha, V.variante
FILAS, SAL = 17_500, E17.SAL
QUITAR = re.compile(r"^(?:centro|hospital|ciudad)|^pais$")
FECHA = re.compile(r"\b(?:19|20)\d\d\b")
MOMENTO = {"diagnostico": 0, "no_consta": 1, "antes_tratamiento": 1, "tratamiento": 2, "seguimiento": 3}
SOLO_NUM = re.compile(r"\s*[~≈]?\s*[-−]?\d[\d.,·]*\s*(?:%|[a-zA-Zµμ/³²^0-9×.]{0,14})\s*")


def meses(t, u):
    v = V.nums(t)
    if not v or v[0] < 0:
        return None
    u = u if u.strip() else t
    return v[0] * 12 if re.search(r"a[ñn]o|year|yr", u, re.I) else v[0] / 30.4 if re.search(r"d[ií]a|day", u, re.I) else v[0] / 4.35 if re.search("sem|week", u, re.I) else v[0] if re.search("mes|month|mo", u, re.I) else None


def ficha(p, e, L):
    """-> ({variable: valor}, {variable: unidad}) de un paciente publicado."""
    por = c.defaultdict(list)
    for v in p["datos"]:
        x = U.dato(v)
        k = x["variable"]
        if k in L and not QUITAR.search(k) and not V.FALTA.search(v["valor"]) and v["valor"].strip():
            por[k].append((MOMENTO.get(v["momento"], 1), x["nivel"].strip(), v["valor"].strip(), v["unidad"].strip()))
    f, un = {}, {}
    for k, l in por.items():
        l.sort(key=lambda x: x[0])
        if k in V.EDAD + V.TAM:
            for _, _, val, u in l:
                if k in V.EDAD and re.search(r"\d0['’]?s\b|[<>≥≤]", val):
                    f.setdefault("grupo_edad", val)
                    continue
                y = [R.meses_a_anos(z, u or (val if re.search("month|mes|day|d[ií]a|week|seman", val, re.I) else "")) if k in V.EDAD else R.a_cm(z, u or ("mm" if "mm" in val else "")) for z in V.nums(val)]
                y = [z for z in y if z is not None and 0 <= z <= (105 if k in V.EDAD else 60)]
                if y:
                    f[k], un[k] = (y[0], "años") if k in V.EDAD else (max(y), "cm")
                    break
            continue
        _, niv, val, u = l[0]
        if SOLO_NUM.fullmatch(val) and len(V.nums(val)) == 1 and not niv and k not in V.CANON:
            f[k], un[k] = V.nums(val)[0], u or re.sub(r"^[\s~≈\d.,·−-]+", "", val)
            continue
        o = []
        for _, niv, val, u in l:                             # varios hallazgos: «CD34: positivo; desmina: negativo»
            t = niv if niv and re.fullmatch(r"(?:1|\+|x|yes|s[ií]|present|presente)", val, re.I) else f"{niv}: {val}" if niv and niv.lower() not in val.lower() else val
            t = sin_fecha(t + (f" {u}" if u and SOLO_NUM.fullmatch(val) and u not in val else ""))
            if t not in o:
                o.append(t)
        if k in V.CANON or k in E17.V_UNO:
            o = o[:1]
        f[k] = "; ".join(o)[:400]
    if "ano_diagnostico" in f:
        m = FECHA.search(str(int(f["ano_diagnostico"])) if isinstance(f["ano_diagnostico"], float) else f["ano_diagnostico"])
        f["ano_diagnostico"] = m.group() if m else ""
    if "histologia_definitiva" not in f and len(e["histologias"]) == 1:
        f["histologia_definitiva"] = e["histologias"][0]
    d = p["desenlace"]
    if d["estado_vital"] != "no_consta":
        f["estado_vital"] = d["estado_vital"]
        t = meses(d["tiempo"], d["unidad"])
        if t is not None and t <= 900:
            f["os_meses"], f["os_evento"], f["os_origen"] = t, float(d["estado_vital"] != "vivo"), d["origen_tiempo"]
    return f, un


def main():
    lv, A = E17.lista(), E17.fichas()
    L, cab, P, fuera = set(lv), E17.FIJAS + lv, [], c.Counter()
    for d in corpus.leer():
        if d["diseno"] != "casos":
            continue
        e = d["extraccion"]
        for p in e["pacientes"]:
            f, un = ficha(p, e, L)
            h = str(f.get("histologia_definitiva", ""))
            if h and not V.sarcoma(h):
                fuera["no es sarcoma"] += 1
            elif len(f) < 4:
                fuera["casi sin datos"] += 1
            else:
                todas = {N.histologia(x) for x in e["histologias"]}
                n = N.histologia(h) or (next(iter(todas)) if h and len(todas) == 1 else None) or ""
                E17.anatomia([f], V)
                P.append((d, p["id"], f, un, n))
    raro = c.Counter(x[4] for x in P)
    extra = FILAS - 2 * len(P)                               # todos: el real y una variante; lo que falta, a las histologías con menos casos
    orden = sorted(range(len(P)), key=lambda i: (P[i][4] == "", raro[P[i][4]], P[i][0]["pmcid"], P[i][1]))
    mas = c.Counter(orden[j % len(orden)] for j in range(max(0, extra)))
    if extra < 0:
        raise SystemExit("hay más pacientes de los que caben")
    n, un_ = c.Counter(), []
    os.makedirs(SAL, exist_ok=True)
    with gzip.open(os.path.join(SAL, "casos.csv.gz"), "wt", encoding="utf-8", newline="", compresslevel=5) as fh:
        w = csv.DictWriter(fh, cab, restval="", extrasaction="ignore")
        w.writeheader()
        for i, (d, pid, f, un, h) in enumerate(P):
            e, pm = d["extraccion"], d["pmcid"]
            g = np.random.default_rng(zlib.crc32(f"{pm}{pid}".encode()))
            un_ += [(pm, pid, k, u) for k, u in un.items() if u]
            t = lambda k: f.get(k) if isinstance(f.get(k), str) else ""     # noqa: E731
            fijo = dict(pmcid=pm, anio_publicacion=A[pm][0], licencia=A[pm][1], grupo_tumoral=e["grupo_tumoral"], paciente_origen=f"{pm}-{pid}", relaciones_propias="paciente real", histologia_relacionada="sí: paciente real",
                        sexo_norm=N.sexo(t("sexo")) or ("mujer" if e["grupo_tumoral"] == "uterino" else ""), histologia_norm=h, localizacion_norm=N.localizacion(t("localizacion_principal")) or "")
            for j in range(2 + mas[i]):
                x = dict(f if j == 0 else variante(f, g), **fijo, id=f"{pm}-{pid}-{'real' if j == 0 else f'v{j}'}", record_type="real_extraido" if j == 0 else "sintetico_de_caso")
                n[x["record_type"]] += 1
                w.writerow({k: (f"{y:.4g}" if isinstance(y, float) else re.sub(r"[\r\n]+", " ", str(y))) for k, y in x.items()})
    with open(os.path.join(SAL, "unidades_casos.csv"), "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([("pmcid", "paciente", "variable", "unidad")] + un_)
    with gzip.open(os.path.join(SAL, "dataset.csv.gz"), "wt", encoding="utf-8", newline="", compresslevel=5) as o:
        for i, q in enumerate(("estudios.csv.gz", "casos.csv.gz")):
            with gzip.open(os.path.join(SAL, q), "rt", encoding="utf-8", newline="") as f:
                q = f.readline().rstrip() + "\r\n"
                if i == 0:
                    ref = q
                    o.write(q)
                elif q != ref:
                    raise SystemExit("las columnas de estudios y casos no coinciden: vuelve a ejecutar el paso 17")
                shutil.copyfileobj(f, o)
    print("pacientes", len(P), "| fuera", dict(fuera), "| filas", dict(n), sum(n.values()), "| variantes por paciente", dict(c.Counter(1 + mas[i] for i in range(len(P)))))


if __name__ == "__main__":
    main()
