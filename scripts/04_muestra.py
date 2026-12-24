# -*- coding: utf-8 -*-
"""Elige los 80 artículos de la revisión clínica: 50 estudios y 30 casos, en dos tandas (20 y 60).

Cribado mínimo (solo para la muestra; el corpus no se filtra): el título nombra un sarcoma o tumor afín, es un
artículo original de pacientes humanos y tiene cuerpo. Los estudios deben tener al menos una tabla legible.
Dentro de cada diseño se reparte por grupo tumoral y época, y el orden lo da el hash del PMCID (reproducible).

Salida: config/muestra_revision.csv
"""
import csv, hashlib, os, re, sys
from collections import Counter, defaultdict
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import articulo as A                                       # noqa: E402

GRUPOS = [("gist", r"gastrointestinal stromal|\bgists?\b"), ("ewing", r"ewing"), ("kaposi", r"kaposi"),
          ("rabdomiosarcoma", r"rhabdomyosarcom|rhabdoid"),
          ("uterino", r"(uter|endometr|myometr|cervi|gyn[ae]+colog).*(sarcom)|sarcom.*(uter|endometr)|carcinosarcom"),
          ("mamario", r"(breast|mammary).*sarcom|phyllodes|sarcom.*breast"),
          ("oseo", r"osteosarcom|chondrosarcom|chordoma|bone sarcom|bone tumou?r|giant cell tumou?r of bone"),
          ("spb", r"sarcoma|desmoid|solitary fibrous|malignant peripheral nerve sheath|\bmpnst\b|"
                  r"h[a]?emangioendothelioma|malignant fibrous histiocytoma|desmoplastic small round|\bpecoma")]
# "sarcomatoid" y "sarcoidosis" no son sarcomas; "rat sarcoma" es el gen RAS
NO = re.compile(r"sarcomatoid|rat sarcoma|sarcoma vir|\b(murine|mice|mouse|rats?|canine|feline|dogs?|cats?|zebrafish|"
                r"xenograft|in vitro|cell lines?|bovine|equine|veterinary)\b|systematic review|meta-analysis|"
                r"review of the literature$|protocol|mendelian|mimick", re.I)
CLINICA = re.compile(r"\bages?\b|\bsex\b|gender|surviv|hazard|recurrence", re.I)   # en las tablas de un estudio
OBJ = {"estudios": (12, 50), "casos": (8, 30)}


def grupo(t):
    return next((g for g, p in GRUPOS if re.search(p, t, re.I)), None)


def main():
    pool = defaultdict(lambda: defaultdict(list))
    with open(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = re.sub(r"</?\w+>", "", r["titulo"])
            g = grupo(t)
            if not r["estado"].startswith("elegible") or not g or NO.search(t) or r["con_cuerpo"] != "1":
                continue
            if r["tipo_articulo"] in ("review-article", "systematic-review", "protocol", "letter", "correction"):
                continue
            if r["diseno"] == "estudios" and r["n_tablas"] == "0":
                continue
            ep = "hasta_2015" if int(r["anio"]) <= 2015 else "2016_2020" if int(r["anio"]) <= 2020 else "desde_2021"
            pool[r["diseno"]][(g, ep)].append((hashlib.sha256(r["pmcid"].encode()).hexdigest(), dict(r, titulo=t, grupo_tumoral=g, epoca=ep)))
    out = []
    for d, (n1, n) in OBJ.items():
        # reparto en rueda: primero un artículo de cada grupo tumoral, alternando épocas
        est = {k: [r for _, r in sorted(v, key=lambda x: x[0])] for k, v in pool[d].items()}
        eps, sel, vuelta = ["desde_2021", "2016_2020", "hasta_2015"], [], 0
        gs = [g for g, _ in reversed(GRUPOS)]
        while len(sel) < n:
            for i, g in enumerate(gs + ["spb"] * 2):       # el SPB, foco del proyecto, pesa el triple
                for j in range(3):
                    cola = est.get((g, eps[(i + vuelta + j) % 3]))
                    r = None
                    while cola and r is None:
                        c = cola.pop(0)
                        a = A.leer(os.path.join(RAIZ, "data", "xml", c["pmcid"] + ".xml"))
                        if d == "casos" or CLINICA.search(" ".join(c for t in a["tablas"] for f in t["filas"] for c in f)):
                            r = c
                    if r:
                        sel.append(r)
                        break
                if len(sel) == n:
                    break
            vuelta += 1
        for i, r in enumerate(sel):
            out.append(dict(r, tanda=1 if i < n1 else 2))
        print(d, "candidatos", sum(len(v) for v in pool[d].values()), Counter(r["grupo_tumoral"] for r in sel))
    campos = ["tanda", "pmcid", "pmid", "anio", "diseno", "grupo_tumoral", "epoca", "base", "n_tablas", "titulo"]
    with open(os.path.join(RAIZ, "config", "muestra_revision.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(out, key=lambda r: r["tanda"]))
    for r in out:
        if r["tanda"] == 1:
            print(r["pmcid"], r["anio"], r["diseno"], r["grupo_tumoral"], r["base"], r["n_tablas"], r["titulo"][:105])


if __name__ == "__main__":
    main()
