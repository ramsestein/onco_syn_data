# -*- coding: utf-8 -*-
"""Embudo de elegibilidad: ÉTICA -> LICENCIA, con el criterio del dataset de anestesia.

1. Ética: el XML contiene aprobación de comité, consentimiento o su exención (minería de texto).
   La ética dudosa (mención sin aprobación reconocible o solo de animales) también queda fuera.
2. Licencia: comercial (CC BY, BY-SA, CC0, PD) o no comercial (BY-NC, BY-NC-SA). Fuera sin derivados (ND)
   y desconocida. Se lee del XML; si el XML no trae URL de Creative Commons se usa `license_code` de PMC.
   Si XML y PMC no caen en la misma categoría, se aplica la más restrictiva.
Los artículos retractados quedan fuera antes de empezar.

Además etiqueta (no filtra): diseño según la búsqueda, año, idioma y si se apoya en SEER/NCDB.

Salida: data/elegibilidad/articulos.csv, etica.jsonl y results/embudo.json
"""
import argparse, csv, json, os, re
import xml.etree.ElementTree as ET
from collections import Counter
from multiprocessing import Pool

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XML, META = os.path.join(RAIZ, "data", "xml"), os.path.join(RAIZ, "data", "meta")

# --- ética: mismos patrones que mine_ethics.py (anestesia) ---
HEAD = re.compile(r"ethic|institutional review|\birb\b|consent|helsinki|"
                  r"statement of human|human (and animal )?rights|patient perspective", re.I)
BODY = re.compile(
    r"ethic\w*\s+(committee|board|review|approval|clearance|commission|council)|"
    r"(committee|board)\s+(of|on|for)\s+(\w+\s+){0,3}ethic|research ethics|"
    r"institutional review board|\bIRB\b|review board|"
    r"declaration of helsinki|helsinki declaration|"
    r"informed consent|consent (was|were|has been|had been) (obtained|waived|given|provided)|"
    r"(waiver|waived|exempt\w*) (of|from|the)?\s*(the )?(need for |requirement for )?"
    r"(informed |written )?(consent|ethic\w+|review|approval)|"
    r"consent for publication|consent to publish", re.I)
SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")
WS = re.compile(r"\s+")
CC = re.compile(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z0-9-]+)", re.I)
SEER = re.compile(r"\bSEER\b|Surveillance,? Epidemiology,? and End Results")
NCDB = re.compile(r"\bNCDB\b|National Cancer Data ?[Bb]ase")
# Una declaración vale si una misma frase habla de ética/consentimiento Y dice que se obtuvo, se eximió o se cumplió.
CLAVE = re.compile(r"ethic|\u00e9tic|consent|review board|\bIRB\b|\bREB\b|declaration of helsinki|helsinki declaration|윤리|伦理|倫理", re.I)
APROB = re.compile(r"approv|obtain|acquir|waiv|exempt|provid|\bgave\b|given|giving|\bsign|\btaken\b|\btook\b|getting|\bgot\b|"
                   r"received|granted|secured|collected|"
                   r"(not|n't) (\w+ )?(required|necessary|needed|require|need)|unnecessary|no need|"
                   r"in accordance|accordance with|complied|compli(es|ant)|conform|adher|according to|followed|consented|agreed|"
                   r"permission|permitted|authori[sz]|clearance|accept|"
                   r"(IRB|protocol|approval|reference|committee)\W{0,3}(no|number|nr|id|#)\b|승인|批准|承認|aprova|aprob", re.I)
EXIME = re.compile(r"waiv|exempt|not (\w+ )?(required|necessary|needed)|unnecessary|no need|impossible|deceased", re.I)
NIEGA = re.compile(r"did(n't| not) (receive|seek|have)|(did|could|was|were|has|have|had) not (been )?obtain|not obtain|without (\w+ )?(informed )?consent|no (\w+ )?consent (is|was|has)", re.I)
ANIMAL = re.compile(r"animal|\bmice\b|mouse|\bdogs?\b|canine|feline|IACUC", re.I)
HUMANO = re.compile(r"patient|human|participant|subjects|guardian|parent|informed consent|institutional review board|\bIRB\b", re.I)
AVISO_RETRACTACION = re.compile(r"retracted this article|this article has been retracted|article is retracted", re.I)


def valida(bloques):
    """bloques: [(titulo, texto)]. El título aporta el tema, pero la aprobación debe estar en el texto."""
    todo = " ".join(h + " " + t for h, t in bloques)
    if ANIMAL.search(todo) and not HUMANO.search(todo):
        return False
    for h, t in bloques:
        for s in SPLIT.split(t):
            if not (CLAVE.search(h) or CLAVE.search(s)) or not APROB.search(s):
                continue
            if NIEGA.search(s) and not EXIME.search(s):
                continue
            if ANIMAL.search(h + s) and not HUMANO.search(h + " " + s):
                continue
            if re.search(r"conflicts? of interest|competing interest", s, re.I) and not CLAVE.search(s):
                continue
            return True
    return False


ORDEN = {"comercial": 0, "no_comercial": 1, "sin_derivados": 2, "desconocida": 3}


def loc(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def txt(e):
    return WS.sub(" ", "".join(e.itertext())).strip()


def etica(root):
    vistos, bl = set(), []
    for el in root.iter():
        if loc(el) in ("sec", "notes", "fn"):
            h = " ".join([v for k, v in el.attrib.items() if k in ("sec-type", "notes-type", "fn-type")]
                         + [txt(c) for c in el if loc(c) in ("title", "label")])
            if h and len(h) < 200 and HEAD.search(h):
                t = " ".join(x for x in (txt(c) for c in el if loc(c) not in ("title", "label")) if x)
                if len(t) > 15 and t not in vistos:
                    vistos.add(t)
                    bl.append((h, t))
    if bl:
        return " | ".join(f"{h}: {t}" for h, t in bl if not any(t != o and t in o for _, o in bl))[:1200], "seccion", valida(bl)
    fr = []
    for el in root.iter():
        if loc(el) == "p":
            t = txt(el)
            if BODY.search(t):
                fr += [s for s in SPLIT.split(t) if BODY.search(s) and 20 < len(s) < 700 and s not in fr]
        if len(fr) >= 4:
            break
    return (" ".join(fr[:4])[:900], "frase", valida([("", s) for s in fr])) if fr else ("", "", False)


def cat(cod):
    c = (cod or "").lower().replace("cc ", "").replace("cc-", "").replace(" ", "-").strip("-")
    if c in ("by", "by-sa", "cc0", "0", "zero", "mark", "pd"):
        return "comercial"
    if "nd" in c.split("-"):
        return "sin_derivados"
    if "nc" in c.split("-"):
        return "no_comercial"
    return "desconocida"


def uno(pmc):
    m = json.load(open(os.path.join(META, pmc + ".json"), encoding="utf-8"))
    r = {"pmcid": pmc, "pmid": m.get("pmid") or "", "doi": m.get("doi") or "", "titulo": m.get("title") or "",
         "retractado": int(bool(m.get("is_retracted"))), "licencia_pmc": m.get("license_code") or ""}
    try:
        root = ET.parse(os.path.join(XML, pmc + ".xml")).getroot()
    except ET.ParseError:
        return dict(r, error="xml_ilegible"), ""
    art = root if loc(root) == "article" else next((e for e in root.iter() if loc(e) == "article"), root)
    r["idioma"] = next((v for k, v in art.attrib.items() if k.endswith("lang")), "")
    r["tipo_articulo"] = art.get("article-type", "")
    am = next((e for e in art.iter() if loc(e) == "article-meta"), art)
    ys = [int(y.text) for d in am if loc(d) == "pub-date" for y in d if loc(y) == "year" and (y.text or "").strip().isdigit()]
    r["anio"] = min(ys) if ys else ""
    perm = next((e for e in am if loc(e) == "permissions"), None)
    ptx = ""
    if perm is not None:
        ptx = txt(perm) + " " + " ".join(v for c in perm.iter() for k, v in c.attrib.items() if k.endswith("href"))
    codes = {c.lower() for c in CC.findall(ptx)}
    cx = max((cat(c) for c in codes), key=ORDEN.get) if codes else None
    cp = cat(r["licencia_pmc"])
    r["licencia_xml"] = "+".join(sorted(codes))
    if cx is None or cx == "desconocida":
        r["base"] = cp
    elif cp == "desconocida":
        r["base"] = cx
    else:
        r["base"] = max(cx, cp, key=ORDEN.get)
    r["licencia_discrepa"] = int(cx is not None and cp != "desconocida" and cx != cp)
    et, fu, vale = etica(art)
    r["etica"] = fu
    # excluida por decisión del usuario: menciona la ética, pero sin aprobación, exención o cumplimiento reconocible
    r["etica_dudosa"] = int(bool(et) and not vale)
    if AVISO_RETRACTACION.search(et):
        r["retractado"] = 1
    cuerpo = next((e for e in art if loc(e) == "body"), None)
    r["con_cuerpo"] = int(cuerpo is not None and len(txt(cuerpo)) > 500)
    r["n_tablas"] = sum(1 for e in art.iter() if loc(e) == "table-wrap")
    ab = " ".join(txt(e) for e in am if loc(e) == "abstract") + " " + r["titulo"]
    r["fuente_registro"] = "+".join(n for n, x in (("SEER", SEER), ("NCDB", NCDB)) if x.search(ab))
    return r, et


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int)
    a = ap.parse_args()
    dst = os.path.join(RAIZ, "data", "elegibilidad")
    os.makedirs(dst, exist_ok=True)
    os.makedirs(os.path.join(RAIZ, "results"), exist_ok=True)
    with open(os.path.join(RAIZ, "data", "busqueda", "articulos.csv"), encoding="utf-8") as f:
        dis = {r["pmid"]: r for r in csv.DictReader(f)}
    hay = {f[:-5] for f in os.listdir(META) if f.endswith(".json")}
    ids = sorted(f[:-4] for f in os.listdir(XML) if f.endswith(".xml") and f[:-4] in hay)[: a.n]
    filas, emb = [], {}
    with Pool(max(1, (os.cpu_count() or 2) - 2)) as pool, \
            open(os.path.join(dst, "etica.jsonl"), "w", encoding="utf-8", newline="\n") as fe:
        for r, et in pool.imap(uno, ids, chunksize=50):
            d = dis.get(str(r["pmid"]), {})
            r["casos"], r["observacionales"], r["ensayos"] = (int(d.get(k, 0)) for k in ("casos", "observacionales", "ensayos"))
            r["diseno"] = "casos" if r["casos"] else "estudios" if r["observacionales"] or r["ensayos"] else "sin_cruce"
            if r.get("error"):
                e = r["error"]
            elif r["retractado"]:
                e = "retractado"
            elif not r["etica"]:
                e = "sin_etica"
            elif r["etica_dudosa"]:
                e = "etica_dudosa"
            elif r["base"] not in ("comercial", "no_comercial"):
                e = "licencia_" + r["base"]
            else:
                e = "elegible_" + r["base"]
            r["estado"] = e
            filas.append(r)
            if et:
                fe.write(json.dumps({"pmcid": r["pmcid"], "etica": et}, ensure_ascii=False) + "\n")
    campos = ["pmcid", "pmid", "doi", "anio", "idioma", "tipo_articulo", "diseno", "casos", "observacionales", "ensayos",
              "estado", "base", "licencia_xml", "licencia_pmc", "licencia_discrepa", "etica", "etica_dudosa", "retractado", "con_cuerpo",
              "n_tablas", "fuente_registro", "titulo", "error"]
    with open(os.path.join(dst, "articulos.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, campos, restval="")
        w.writeheader()
        w.writerows(filas)
    for d in ("casos", "estudios", "sin_cruce", "TOTAL"):
        c = Counter(r["estado"] for r in filas if d in (r["diseno"], "TOTAL"))
        emb[d] = {"descargados": sum(c.values()), **dict(sorted(c.items()))}
    ok = [r for r in filas if r["estado"].startswith("elegible")]
    emb["elegibles"] = {"sin_cuerpo": sum(not r["con_cuerpo"] for r in ok), "sin_tablas": sum(not r["n_tablas"] for r in ok),
                        "licencia_discrepa": sum(r["licencia_discrepa"] for r in ok),
                        "etica": dict(Counter(r["etica"] for r in ok)),
                        "fuente_registro": dict(Counter(r["fuente_registro"] for r in ok if r["fuente_registro"])),
                        "decada": dict(sorted(Counter(str(r["anio"])[:3] + "0" for r in ok).items()))}
    if a.n is None:
        json.dump(emb, open(os.path.join(RAIZ, "results", "embudo.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(emb, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
