# -*- coding: utf-8 -*-
"""Extracción -> una fila por dato, con comprobaciones automáticas contra el texto del artículo.

Las comprobaciones detectan citas y cifras inventadas. NO detectan un dato real asignado al grupo o al concepto
equivocado: eso es lo que mira el revisor clínico.
"""
import re
import unicodedata
NUM = re.compile(r"\d+(?:[.,·]\d+)*")


def norma(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[‐‑‒–—−]", "-", s).replace("·", ".")
    s = re.sub(r"[“”«»\"'’‘`´]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def avisos(doc, valores, cita, grupo=None, grupos=()):
    """doc ya normalizado. Lista de avisos (vacía si todo cuadra)."""
    out, c = [], norma(cita)
    if not c:
        out.append("sin cita")
    else:
        trozos = [x.strip() for x in re.split(r"\.\.\.|…", c) if x.strip()]
        if not all(x in doc for x in trozos):          # dos filas unidas con ";": cada una entera debe estar
            trozos = [y.strip() for x in trozos for y in ([x] if x in doc else x.split(";")) if y.strip()]
        if not all(x in doc for x in trozos):
            out.append("la cita no aparece en el artículo")
    nums = {n for v in valores for n in NUM.findall(norma(v))}
    # "1106" vale por "1,106" y "(16,2%)" por "(16, 2%)": son formas de escribir la misma cifra
    plano = lambda s: re.sub(r"(?<=\d), ?(?=\d)", "", s)                                             # noqa: E731
    faltan = sorted(n for n in nums if not re.search(r"(?<![\d.,])" + re.escape(n) + r"(?![\d]|[.,]\d)", doc)
                    and not re.search(r"(?<![\d.])" + re.escape(plano(n)) + r"(?![\d]|\.\d)", plano(doc)))
    if faltan:
        out.append("cifra ausente del artículo: " + ", ".join(faltan))
    elif c and nums and not all(re.search(r"(?<!\d)" + re.escape(n) + r"(?!\d)", c) 
                                  or re.search(r"(?<![\d.])" + re.escape(plano(n)) + r"(?![\d]|\.\d)", plano(c)) for n in nums):
        out.append("la cita no contiene la cifra")
    if grupo is not None and grupo not in grupos:
        out.append(f"grupo sin definir: {grupo}")
    return out


def filas(o, documento):
    """Lista de dicts: tipo, variable, valor, grupo, detalle, cita, ubicacion, aviso."""
    e, doc, out = o["extraccion"], norma(documento), []

    def mete(tipo, variable, valor, grupo, detalle, x, comprobar, gid=None, gids=()):
        out.append({"tipo": tipo, "variable": variable, "valor": valor, "grupo": grupo, "bruto": x,
                    "detalle": "; ".join(d for d in detalle if d and not d.endswith(": ")), "cita": x["cita"],
                    "ubicacion": x["ubicacion"], "aviso": "; ".join(avisos(doc, comprobar, x["cita"], gid, gids))})
    def con_unidad(v, u):                  # el valor literal a veces ya trae la unidad ("4 years")
        return v if not u or re.search(r"[a-zµ%]{2,}|%", v, re.I) else f"{v} {u}"

    if o["diseno"] == "casos":
        for p in e["pacientes"]:
            for d in p["datos"]:
                mete("Dato", d["variable"], con_unidad(d["valor"], d["unidad"]), p["id"],
                     [d["nivel"], "rótulo: " + d["etiqueta"], "momento: " + d["momento"]], d, [d["valor"]])
            s = p["desenlace"]
            if s["estado_vital"] != "no_consta" or s["tiempo"]:
                mete("Supervivencia", "estado_vital", f"{s['estado_vital']} · {s['tiempo']} {s['unidad']}".strip(" ·"), p["id"],
                     ["enfermedad: " + s["enfermedad"], "desde: " + s["origen_tiempo"]], s, [s["tiempo"]])
        return out
    g = {x["id"]: x for x in e["grupos"]}
    nom = {k: f"{v['descripcion']} (n={v['n'] or '?'})" for k, v in g.items()}
    for d in e["datos"]:
        for v in d["valores"]:
            ud = "" if d["formato"] in ("n", "pct", "n_pct") else d["unidad"]
            mete("Dato", d["variable"], con_unidad(v["valor"], ud), nom.get(v["grupo"], v["grupo"]),
                 [d["nivel"], "rótulo: " + d["etiqueta"], "formato: " + d["formato"], "momento: " + d["momento"], "p: " + d["p"]],
                 d, [v["valor"]], v["grupo"], g)
    for d in e["supervivencia"]:
        mete("Supervivencia", d["desenlace"], d["valor"] + (f" ({d['ic95']})" if d["ic95"] else ""), nom.get(d["grupo"], d["grupo"]),
             [d["formato"], f"a {d['tiempo']} {d['unidad']}" if d["tiempo"] else "unidad: " + d["unidad"], "desde: " + d["origen_tiempo"],
              "evento: " + d["evento"], "p: " + d["p"]], d, [d["valor"], d["ic95"], d["tiempo"]], d["grupo"], g)
    for d in e["efectos"]:
        mete("Efecto", d["variable"], f"{d['medida'].upper()} {d['valor']}" + (f" ({d['ic95']})" if d["ic95"] else ""),
             nom.get(d["grupo"], d["grupo"]),
             [f"{d['categoria'] or '?'} frente a {d['referencia'] or 'referencia no indicada'}", "sobre: " + d["desenlace"],
              d["ajustado"], "covariables: " + d["covariables"], "desde: " + d["origen_tiempo"], "p: " + d["p"]],
             d, [d["valor"], d["ic95"]], d["grupo"], g)
    for d in e["relaciones"]:
        mete("Relación", f"{d['variable_a']} × {d['variable_b']}", d["valor"] or f"p {d['p']}", nom.get(d["grupo"], d["grupo"]),
             [d["prueba"], "p: " + d["p"]], d, [d["valor"]], d["grupo"], g)
    return out
