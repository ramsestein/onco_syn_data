# -*- coding: utf-8 -*-
"""XML JATS de PMC -> texto numerado por bloques, listo para extraer y para comprobar citas.

A diferencia del lector de anestesia: expande las celdas combinadas (colspan/rowspan), de modo que cada
celda queda bajo su columna real, y no recorta el texto.
"""
import re
import xml.etree.ElementTree as ET

WS = re.compile(r"\s+")
FUERA = re.compile(r"^(references?|bibliography|acknowledg|conflicts?|competing|author.? contribution|funding|"
                   r"data availability|supplementary|abbreviations?|consent|ethic)", re.I)


def loc(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _crudo(e, saltar):
    out = [e.text or ""]
    for c in e:
        n = loc(c)
        if n and n not in saltar:
            s = _crudo(c, saltar)
            # superíndice separado con ^: "12" con nota 2 no puede leerse como 122
            out.append("^" + s.strip() if n == "sup" and s.strip() else " " if n == "break" else s)
        out.append(c.tail or "")
    return "".join(out)


def txt(e, saltar=()):
    """Texto de un nodo, omitiendo los hijos indicados (conserva lo que va detrás de ellos)."""
    return WS.sub(" ", _crudo(e, saltar))


def _span(c, k):
    try:
        return max(1, min(60, int(c.get(k, "1"))))
    except ValueError:
        return 1


def rejilla(tabla):
    """Filas de una <table> con las celdas combinadas repetidas en todas las posiciones que ocupan."""
    filas, pend = [], {}          # pend: columna -> [filas que le quedan, texto]
    seccion = {id(tr): id(s) for s in tabla.iter() if loc(s) in ("thead", "tbody", "tfoot") for tr in s if loc(tr) == "tr"}
    previa = None
    for tr in (e for e in tabla.iter() if loc(e) == "tr"):
        if seccion.get(id(tr)) != previa:      # como en HTML, un rowspan no pasa de la cabecera al cuerpo
            pend, previa = {}, seccion.get(id(tr))
        fila, col = [], 0

        def arrastra():
            nonlocal col
            while col in pend:
                fila.append(pend[col][1])
                pend[col][0] -= 1
                if not pend[col][0]:
                    del pend[col]
                col += 1
        for c in (c for c in tr if loc(c) in ("td", "th")):
            arrastra()
            t, rs = txt(c).strip(), _span(c, "rowspan")
            for _ in range(_span(c, "colspan")):
                fila.append(t)
                if col in pend:                # solapamiento: la celda ancha consume el arrastre de esa fila
                    pend[col][0] -= 1
                    if not pend[col][0]:
                        del pend[col]
                if rs > 1:
                    pend[col] = [rs - 1, t]
                col += 1
        arrastra()
        if any(fila):
            filas.append(fila)
    return filas


def leer(ruta):
    root = ET.parse(ruta).getroot()
    art = root if loc(root) == "article" else next(e for e in root.iter() if loc(e) == "article")
    meta = next(e for e in art.iter() if loc(e) == "article-meta")
    titulo = next((txt(e).strip() for e in meta.iter() if loc(e) == "article-title"), "")
    bloques = []                  # (sección, texto)
    for a in (e for e in meta if loc(e) == "abstract"):
        bloques.append(("Abstract", txt(a).strip()))

    def recorre(nodo, sec):
        for c in nodo:
            n = loc(c)
            if n == "sec":
                h = next((txt(x).strip() for x in c if loc(x) == "title"), "")
                if not FUERA.search(h):
                    recorre(c, (sec + " > " + h).strip(" >") if h else sec)
            elif n in ("p", "list", "disp-quote", "statement", "def-list", "boxed-text"):
                t = txt(c, {"table-wrap", "fig", "supplementary-material"}).strip()
                if t:
                    bloques.append((sec or "Texto", t))
    cuerpo = next((e for e in art if loc(e) == "body"), None)
    if cuerpo is not None:
        recorre(cuerpo, "")
    tablas, imagen = [], []
    for i, w in enumerate((e for e in art.iter() if loc(e) == "table-wrap"), 1):
        lab = next((txt(x).strip() for x in w if loc(x) == "label"), "") or f"Tabla sin número {i}"
        cap = next((txt(x).strip() for x in w if loc(x) == "caption"), "")
        pie = " ".join(txt(x).strip() for x in w if loc(x) == "table-wrap-foot")
        filas = [f for t in w.iter() if loc(t) == "table" for f in rejilla(t)]
        cab = next((sum(bool(txt(r).strip()) for r in h if loc(r) == "tr") for h in w.iter() if loc(h) == "thead"), 0)
        tablas.append({"label": lab, "caption": cap, "filas": filas, "pie": pie, "n_cab": min(cab, max(0, len(filas) - 1))})
        if not filas:
            imagen.append(lab)
    figs = []
    for f in (e for e in art.iter() if loc(e) == "fig"):
        figs.append((next((txt(x).strip() for x in f if loc(x) == "label"), "Figura"),
                     next((txt(x).strip() for x in f if loc(x) == "caption"), "")))
    return {"titulo": titulo, "bloques": bloques, "tablas": tablas, "figuras": figs, "tablas_imagen": imagen}


def texto(a):
    """Documento completo que ve el modelo; también es la referencia para comprobar las citas."""
    out, prev = [f"TÍTULO: {a['titulo']}"], None
    for sec, t in a["bloques"]:
        if sec != prev:
            out.append(f"\n## {sec}")
            prev = sec
        out.append(t)
    for t in a["tablas"]:
        out.append(f"\n## {t['label']}: {t['caption']}")
        out += [" | ".join(f) for f in t["filas"]] or ["(tabla publicada como imagen: contenido no disponible)"]
        if t["pie"]:
            out.append("Notas: " + t["pie"])
    if a["figuras"]:
        out.append("\n## Pies de figura")
        out += [f"{l}: {c}" for l, c in a["figuras"]]
    return "\n".join(out)
