# -*- coding: utf-8 -*-
"""Genera las filas de estudios: cada artículo, solo con lo suyo, y nunca más pacientes de los que tuvo.

Salida: salida/dataset/estudios.csv.gz (una fila = un diagnóstico), articulos.csv (qué aporta y qué se supuso en cada uno), unidades.csv.
"""
import collections as c, concurrent.futures as cf, csv, gzip, json, os, re, sys, zlib
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
FILAS, PARTES, TOPE, SAL = 332_500, 6, 214, os.path.join(RAIZ, "salida", "dataset")
FIJAS = ["id", "record_type", "pmcid", "anio_publicacion", "licencia", "registro", "grupo_tumoral", "pais", "periodo_diagnostico", "grupos_articulo", "paciente_origen", "relaciones_propias", "supuestos", "histologia_relacionada", "tamano_grupo", "sexo_norm", "histologia_norm", "localizacion_norm", "os_meses", "os_evento", "os_origen"]


def lista():
    with open(os.path.join(RAIZ, "config", "variables_finales.csv"), encoding="utf-8-sig") as f:
        return [r["variable"] for r in csv.DictReader(f) if r["tipo"] != "desenlace"]


V_UNO = {"lateralidad", "profundidad", "estado_vital", "grupo_edad", "ecog_basal", "estadio_ajcc", "ano_diagnostico"}      # de estas, un solo valor por paciente
GINE = re.compile(r"uter|endometr|ovar|vagin|vulv|cervix|myometr|miometr|fallopian", re.I)


def anatomia(filas, V):
    """Un hombre no puede tener un tumor uterino: se intercambia el sexo con una mujer del mismo grupo, sin cambiar los totales."""
    gin = lambda f: any(GINE.search(str(f.get(k, ""))) for k in ("histologia_definitiva", "localizacion_principal", "localizacion_especifica")) or V.N.histologia(str(f.get("histologia_definitiva", ""))) in ("estroma_endometrial", "adenosarcoma")     # noqa: E731
    sx = [V.N.sexo(f["sexo"]) if isinstance(f.get("sexo"), str) else None for f in filas]
    libres = [i for i, f in enumerate(filas) if sx[i] == "mujer" and not gin(f)]
    for i, f in enumerate(filas):
        if sx[i] == "hombre" and gin(f):
            j = next((j for j in libres if filas[j].get("grupos_articulo") == f.get("grupos_articulo")), libres[0] if libres else None)
            if j is None:
                f["sexo"] = ""
            else:
                f["sexo"], filas[j]["sexo"] = filas[j]["sexo"], f["sexo"]
                libres.remove(j)


def histologia_relacionada(a, modo, V):
    """¿La histología de la fila va ligada a sus demás datos, o el artículo las da por separado?"""
    if modo != "tablas":
        return "sí: paciente real"
    if a.histologia:
        return "sí: única del artículo"
    if any(k == "histologia_definitiva" for l in a.define.values() for k, _ in l) or sum(bool(a.G[x]["n"]) and len(a.G[x]["d"]) < 60 and V.N.histologia(a.G[x]["d"]) is not None for x in a.G if x != "total") >= 2:
        return "sí: el artículo separa por histología"
    return "no: el artículo no la cruza" if "histologia_definitiva" in a.cat else ""


def fichas():
    """{pmcid: (año, comercial / no_comercial)}: son dos bases y no se pueden mezclar para uso comercial."""
    with open(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv"), encoding="utf-8") as f:
        return {r["pmcid"]: (r[next(k for k in r if k.startswith(("a\u00f1o", "ano", "anio", "year")))], r["estado"].replace("elegible_", "")) for r in csv.DictReader(f)}


def relacion(o):
    a, b = bool(o["cruces"] or o["correlaciones"] or o["pacientes"]), any(r["usar"] for r in o["supervivencia"]) or bool(o["curvas"])
    return "variables y supervivencia" if a and b else "variables" if a else "supervivencia" if b else "ninguna"


def filas_articulo(d, o, L, m, V, lim):
    """-> (filas, resumen). Se descartan controles y tumores que no son sarcoma."""
    g = np.random.default_rng(zlib.crc32(d["pmcid"].encode()))
    a = V.Articulo(d, o, L)
    m = min(m, a.n or 0)
    e, res = d["extraccion"], dict(pmcid=d["pmcid"], titulo=d["titulo"], n_articulo=a.n, modo="", filas=0, sarcoma_pct="", con_os=0, hr_aplicados=0, relaciones_propias=relacion(o), supuestos="")
    if m < 1 or not o["con_datos"]:
        return [], res, a
    filas = None
    if len(o["pacientes"]) >= .3 * (a.n or 1):
        filas = V.pacientes(a, m, g)
        res["modo"] = "pacientes uno a uno"
    if filas is None:
        res["modo"] = "tablas"
        M = max(4 * m, 400)                                  # se generan de sobra y se toma una muestra
        col, D = a.generar(M, g)
        no = np.zeros(M, bool)
        for x, i in D.items():
            if x != "total" and not V.sarcoma(a.G[x]["d"]):
                no |= i
        h = col.get("histologia_definitiva")
        if h is not None:
            mal = {v for v in set(h) if v and not V.sarcoma(v)}
            no |= np.array([v in mal for v in h])
        si = np.flatnonzero(~no)
        res["sarcoma_pct"] = round(100 * len(si) / M, 1)
        m = min(m, round(m * 1.0) if len(si) == M else int(round((a.n or 0) * len(si) / M)))
        if m < 1 or not len(si):
            return [], res, a
        # muestra repartida entre los grupos principales, para no perder los pequeños por azar
        k = np.zeros(M)
        for j, x in enumerate(a.part[0][1] if a.part else []):
            k[D[x]] = j + 1
        q = si[np.lexsort((g.random(len(si)), k[si]))]
        q = q[((np.arange(m) + g.random()) * len(q) / m).astype(int) % len(q)]
        txt = {x: a.G[x]["d"][:80] for x in D if x != "total"}
        filas = []
        for i in q:
            f = {}
            for v, y in col.items():
                z = y[i]
                if z is None or z == "" or isinstance(z, float) and np.isnan(z):
                    continue
                if v.endswith("_grupo") and v[:-6] in L:
                    v = "grupo_edad" if v.startswith("edad") else "tamano_grupo" if v.startswith("tamano") else v
                    if v in f or v not in lim:
                        continue
                f[v] = float(z) if not isinstance(z, str) else z
            f["grupos_articulo"] = " | ".join(t for x, t in txt.items() if D[x][i])[:400]
            filas.append(f)
        res["con_os"], res["hr_aplicados"] = int(a.con_os), getattr(a, "n_hr", 0)
    res["supuestos"] = "; ".join(sorted(a.sup))
    anatomia(filas, V)
    hr = histologia_relacionada(a, res["modo"], V)
    todas = {V.N.histologia(x) for x in e["histologias"]}      # «Osteoblastic» en un artículo solo de osteosarcoma es osteosarcoma
    unica = todas.pop() if len(todas) == 1 else None
    codigos = {h for _, h in V.N._H}
    for i, f in enumerate(filas):
        for k in V.EDAD + V.TAM:                              # un tramo no va en la columna numérica
            if isinstance(f.get(k), str):
                f.setdefault("grupo_edad" if k in V.EDAD else "tamano_grupo", f.pop(k))
        t = lambda k: f.get(k) if isinstance(f.get(k), str) else ""     # noqa: E731
        f.update(id=f"{d['pmcid']}-{i + 1:04d}", record_type="sintetico_de_estudio", pmcid=d["pmcid"], registro=o["registro"], grupo_tumoral=e["grupo_tumoral"], pais=e["pais"][:80], periodo_diagnostico=e["periodo_diagnostico"][:80],
                 relaciones_propias=res["relaciones_propias"], supuestos=res["supuestos"], histologia_relacionada=hr, sexo_norm=V.N.sexo(t("sexo")) or ("mujer" if e["grupo_tumoral"] == "uterino" else ""), histologia_norm=t("histologia_definitiva") if t("histologia_definitiva") in codigos else V.N.histologia(t("histologia_definitiva")) or (unica or "" if t("histologia_definitiva") else ""), localizacion_norm=V.N.localizacion(t("localizacion_principal")) or "")
    res["filas"] = len(filas)
    return filas, res, a


def parte(k, tope, solo_contar):
    import corpus, generador as V
    P = V._carga("16_relaciones_por_articulo")
    lv = lista()
    L, cab = set(lv), FIJAS + lv
    lim = set(cab)
    D, A = [d for d in corpus.leer() if d["diseno"] == "estudios"][k::PARTES], fichas()
    R, U, fallos = [], [], []
    w = None
    if not solo_contar:
        fh = gzip.open(os.path.join(SAL, f"_parte{k}.gz"), "wt", encoding="utf-8", newline="", compresslevel=5)
        w = csv.DictWriter(fh, cab, restval="", extrasaction="ignore")
    for d in D:
        try:
            f, r, a = filas_articulo(d, P.articulo(d, L), L, tope, V, lim)
        except Exception as e:                               # un artículo raro no para el resto, pero se cuenta
            fallos.append((d["pmcid"], repr(e)[:120]))
            continue
        R.append(r)
        if r["modo"] == "tablas":
            U += [(d["pmcid"], v, u) for v, u in a.unidades.items()]
        elif r["filas"]:                                     # la primera unidad que da para cada variable
            q = {}
            for l in a.propio["pacientes"].values():
                for v, _, _, u, _ in l:
                    if u.strip():
                        q.setdefault(v, "años" if v in V.EDAD else "cm" if v in V.TAM else u)
            U += [(d["pmcid"], v, u) for v, u in q.items()]
        if w:
            for x in f:
                x["anio_publicacion"], x["licencia"] = A[d["pmcid"]]
                w.writerow({v: (f"{y:.4g}" if isinstance(y, float) else re.sub(r"[\r\n]+", " ", str(y))) for v, y in x.items()})
    if w:
        fh.close()
    return R, U, fallos


def main():
    import corpus
    corpus.leer()                                            # deja la copia rápida hecha antes de repartir
    os.makedirs(SAL, exist_ok=True)
    tope = 0 if "recalcular" in sys.argv else TOPE        # «recalcular» vuelve a buscar el tope que da el total pedido
    with cf.ProcessPoolExecutor(PARTES) as ex:
        if not tope:                                         # el tope que da el total pedido, sabiendo cuántos sarcomas hay en cada artículo
            r = [x for q in ex.map(parte, range(PARTES), [10] * PARTES, [True] * PARTES) for x in q[0]]
            n = np.array([round((x["n_articulo"] or 0) * (x["sarcoma_pct"] or 100) / 100) for x in r if x["filas"]])
            tope = next(t for t in range(10, 5000) if np.minimum(n, t).sum() >= FILAS)
        q = list(ex.map(parte, range(PARTES), [tope] * PARTES, [False] * PARTES))
    cab = ",".join(FIJAS + lista()) + "\n"
    with open(os.path.join(SAL, "estudios.csv.gz"), "wb") as f:
        f.write(gzip.compress(cab.encode()))
        for k in range(PARTES):
            p = os.path.join(SAL, f"_parte{k}.gz")
            with open(p, "rb") as h:
                f.write(h.read())
            os.remove(p)
    R, F = sorted((x for z in q for x in z[0]), key=lambda x: x["pmcid"]), [x for z in q for x in z[2]]
    for nom, cab, fil in (("articulos.csv", list(R[0]), [list(x.values()) for x in R]), ("unidades.csv", ["pmcid", "variable", "unidad"], sorted(x for z in q for x in z[1]))):
        with open(os.path.join(SAL, nom), "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows([cab] + fil)
    print("tope por artículo", tope, "| filas", sum(x["filas"] for x in R), "| artículos con filas", sum(x["filas"] > 0 for x in R), "| sin filas", sum(x["filas"] == 0 for x in R), "| fallos", len(F), F[:5])
    print("modo", c.Counter(x["modo"] for x in R if x["filas"]), "| relaciones (filas)", {k: sum(x["filas"] for x in R if x["relaciones_propias"] == k) for k in {x["relaciones_propias"] for x in R}})
    print("supuestos (artículos)", c.Counter(s.split(":")[0] for x in R if x["filas"] for s in x["supuestos"].split("; ") if s))


if __name__ == "__main__":
    main()
