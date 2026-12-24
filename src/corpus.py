# -*- coding: utf-8 -*-
"""Lee las extracciones aplicables. Guarda una copia conjunta (salida/relaciones/_todo.pkl) que se rehace si cambia alguna."""
import glob, json, os, pickle
import formato as F

COPIA = os.path.join(F.RAIZ, "salida", "relaciones", "_todo.pkl")


def leer(modelo="deepseek-flash-low"):
    fs = sorted(f for f in glob.glob(os.path.join(F.RAIZ, "salida", "extraccion", F.VERSION, modelo, "PMC*.json")) if ".fallo" not in f)
    firma = (len(fs), max(map(os.path.getmtime, fs)))
    if os.path.exists(COPIA):
        with open(COPIA, "rb") as g:                         # fichero propio, creado aquí abajo
            f0, d = pickle.load(g)
        if f0 == firma:
            return d
    d = []
    for f in fs:
        with open(f, encoding="utf-8") as g:
            x = json.load(g)
        if x["extraccion"]["aplicable"]:
            d.append({k: x[k] for k in ("pmcid", "diseno", "titulo", "extraccion")})
    os.makedirs(os.path.dirname(COPIA), exist_ok=True)
    with open(COPIA + ".tmp", "wb") as g:
        pickle.dump((firma, d), g)
    os.replace(COPIA + ".tmp", COPIA)
    return d
