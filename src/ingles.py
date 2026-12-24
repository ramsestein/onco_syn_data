# -*- coding: utf-8 -*-
"""Versión en inglés del dataset que se entrega: columnas, definiciones, categorías propias y textos de las celdas."""
import json, os, re
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(RAIZ, "config", "variables_en.txt"), encoding="utf-8") as _f:
    _L = [l.rstrip("\n").split("|", 2) for l in _f if l.strip() and not l.startswith("#")]
COL, DEF = {a: b for a, b, _ in _L}, {a: d for a, _, d in _L}
HIS = dict(osteosarcoma="osteosarcoma", leiomiosarcoma="leiomyosarcoma", ewing="ewing", kaposi="kaposi", liposarcoma="liposarcoma", ups_mfh="ups_mfh", angiosarcoma="angiosarcoma", sinovial="synovial", condrosarcoma="chondrosarcoma", mixofibrosarcoma="myxofibrosarcoma",
           rabdomiosarcoma="rhabdomyosarcoma", lipo_desdiferenciado="lipo_dedifferentiated", gist="gist", mpnst="mpnst", fibroso_solitario="solitary_fibrous", lipo_mixoide="lipo_myxoid", lipo_bien_diferenciado="lipo_well_differentiated", carcinosarcoma="carcinosarcoma", dfsp="dfsp",
           estroma_endometrial="endometrial_stromal", fibrosarcoma="fibrosarcoma", filodes="phyllodes", cordoma="chordoma", rms_embrionario="rms_embryonal", rms_alveolar="rms_alveolar", epitelioide="epithelioid", desmoide="desmoid", asps="asps", dsrct="dsrct",
           hemangioendotelioma_epitelioide="epithelioid_hemangioendothelioma", celulas_claras="clear_cell", adenosarcoma="adenosarcoma", lipo_pleomorfico="lipo_pleomorphic", condrosarcoma_mixoide_extraesq="chondrosarcoma_extraskeletal_myxoid", rms_pleomorfico="rms_pleomorphic", miofibroblastico_inflamatorio="inflammatory_myofibroblastic")
FIJAS = {
    "record_type": {"sintetico_de_estudio": "synthetic_from_study", "sintetico_de_caso": "synthetic_from_case", "real_extraido": "published_case"},
    "licencia": {"comercial": "commercial", "no_comercial": "non_commercial"}, "registro": {},
    "grupo_tumoral": dict(mixto="mixed", spb="sts", oseo="bone", otro="other", kaposi="kaposi", uterino="uterine", ewing="ewing", rabdomiosarcoma="rhabdomyosarcoma", gist="gist", mamario="breast"),
    "relaciones_propias": {"variables y supervivencia": "variables and survival", "variables": "variables", "supervivencia": "survival", "ninguna": "none", "paciente real": "real patient"},
    "histologia_relacionada": {"sí: única del artículo": "yes: only one in the article", "sí: el artículo separa por histología": "yes: the article reports by histology", "no: el artículo no la cruza": "no: not reported by histology", "sí: paciente real": "yes: real patient"},
    "sexo_norm": {"hombre": "male", "mujer": "female"}, "histologia_norm": HIS,
    "localizacion_norm": dict(extremidad_inferior="lower_extremity", extremidad="extremity", tronco_pared="trunk_wall", retroperitoneo_abdomen="retroperitoneum_abdomen", extremidad_superior="upper_extremity", cabeza_cuello="head_neck", genital="genital", torax="thorax", mama="breast"),
    "os_origen": dict(diagnostico="diagnosis", no_consta="not_reported", cirugia="surgery", inicio_tratamiento="treatment_start", otro="other", aleatorizacion_o_inclusion="randomization_or_enrollment", metastasis_o_recaida="metastasis_or_recurrence")}
SUP = {"forma de la curva": "curve shape", "seguimiento": "follow-up", "curva desde muertes y seguimiento": "curve from deaths and follow-up", "curva incoherente en el artículo": "inconsistent curve in the article"}
IGUAL = {"id", "pmcid", "paciente_origen", "registro"}
CORTE, NUM = re.compile(r"( \| |; |: |\n)"), re.compile(r"\d+(?:[.,]\d+)*")
_T, _memo = None, {}


def _tabla():
    global _T
    _T = {}
    with open(os.path.join(RAIZ, "salida", "traduccion", "fragmentos.jsonl"), encoding="utf-8") as f:
        for l in f:
            x = json.loads(l)
            if x["en"] != "=":
                _T[x["es"]] = x["en"]


def texto(v):
    """Texto libre: se traduce por fragmentos y se reponen sus números."""
    if _T is None:
        _tabla()
    if v in _memo:
        return _memo[v]
    p = CORTE.split(v)
    for i in range(0, len(p), 2):
        s = p[i].strip()
        t = _T.get(NUM.sub("#", s))
        if t is not None:
            n = iter(NUM.findall(s))
            p[i] = re.sub("#", lambda m: next(n, "#"), t)
    _memo[v] = "".join(p)
    return _memo[v]


def valor(col, v):
    """Valor de una celda en inglés."""
    if not v or col in IGUAL:
        return v
    if col in FIJAS:
        return FIJAS[col][v]                               # si aparece una categoría nueva debe fallar, no salir en español
    if col == "supuestos":
        return "; ".join("dispersion:" + COL[x[11:]] if x.startswith("dispersion:") else SUP[x] for x in v.split("; "))
    return texto(v)
