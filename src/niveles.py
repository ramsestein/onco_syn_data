# -*- coding: utf-8 -*-
"""Traduce las categorías de los artículos («R1/2», «>5 cm», «ULMS») a niveles comunes. Lo que no se reconoce da None: no se adivina."""
import functools, math, re

_H = [(k, re.compile(p, re.I)) for k, p in [
    ("lipo_desdiferenciado", r"(?:dedifferentiated|desdiferenciado|dediferenciado).{0,12}lipo|lipo\w+ (?:des|de)diferenciado|\bdd-?lp?s\b"),
    ("lipo_bien_diferenciado", r"well[- ]?differentiated lipo|lipo\w+ bien diferenciado|atypical lipomatous|\bwd-?lp?s\b|\balt/wdl"),
    ("lipo_mixoide", r"myxoid(?:[ /-]| and )*(?:round[- ]cell )?lipo|lipo\w+ mixoide|\bmr?c?-?lp?s\b|\bmlps\b"),
    ("lipo_pleomorfico", r"pleomorphic lipo|lipo\w+ pleom[óo]rfico|\bpl[p]?s\b"),
    ("liposarcoma", r"liposarcoma|\blps\b"),
    ("leiomiosarcoma", r"leiom[iy]o ?sarcoma|\bu?lms\b"),
    ("sinovial", r"synovial|sarcoma sinovial"),
    ("mixofibrosarcoma", r"m[iy]xofibrosarcoma|\bmfs\b"),
    ("ups_mfh", r"undifferentiated pleomorphic|pleomorphic undifferentiated|pleom[óo]rfico indiferenciado|indiferenciado pleom[óo]rfico|malignant fibrous histiocytoma|\bups\b|\bmfh\b"),
    ("mpnst", r"peripheral nerve sheath|vaina nerviosa|\bmpnsts?\b|neurofibrosarcoma"),
    ("hemangioendotelioma_epitelioide", r"epithelioid h(?:a)?emangioendothelioma|\be?hehe\b|\behe\b"),
    ("angiosarcoma", r"angiosarcoma"), ("kaposi", r"kaposi"),
    ("rms_alveolar", r"alveolar (?:rhabdo|rms)|rabdo\w+ alveolar|\barms\b"), ("rms_embrionario", r"embryonal (?:rhabdo|rms)|rabdo\w+ embrionario|\berms\b"),
    ("rms_pleomorfico", r"pleomorphic (?:rhabdo|rms)|rabdo\w+ pleom"), ("rabdomiosarcoma", r"rh?abdom[iy]osarcoma|\brms\b"),
    ("ewing", r"ewing|\bpnet\b|primitive neuroectodermal"), ("condrosarcoma_mixoide_extraesq", r"extraskeletal myxoid chondro|\bemc\b"),
    ("condrosarcoma", r"ch?ondrosarcoma"), ("osteosarcoma", r"osteosarcoma|osteogenic sarcoma"),
    ("gist", r"\bgists?\b|gastrointestinal stromal"), ("fibroso_solitario", r"solitary fibrous|fibroso solitario|h(?:a)?emangiopericytoma|\bsft\b"),
    ("dfsp", r"dermatofibrosarcoma|\bdfsp\b"), ("epitelioide", r"epithelioid sarcoma|sarcoma epitelioide"), ("celulas_claras", r"clear[- ]cell sarcoma|sarcoma de c[ée]lulas claras"),
    ("asps", r"alveolar soft[- ]part|\basps\b"), ("dsrct", r"desmoplastic small|\bdsrct\b"), ("desmoide", r"desmoid|aggressive fibromatosis|fibromatosis agresiva"),
    ("estroma_endometrial", r"endometrial stromal|estroma endometrial|\b[lh]g-?ess\b"), ("adenosarcoma", r"adenosarcoma"), ("carcinosarcoma", r"carcinosarcoma|mixed m[üu]llerian"),
    ("fibrosarcoma", r"(?<!myxo)(?<!mixo)fibrosarcoma"), ("cordoma", r"chordoma|cordoma"), ("filodes", r"phyllodes|filodes"), ("miofibroblastico_inflamatorio", r"inflammatory myofibroblastic tumou?r"),
]]
_L = [(k, re.compile(p, re.I)) for k, p in [
    ("cabeza_cuello", r"head|neck|cabeza|cuello|orbit|scalp|\bface\b|mandib|maxill|nasal|pharyn|laryn|tongue|oral|parameningeal|sinus|skull|\bh&n\b"),
    ("retroperitoneo_abdomen", r"retroperit|abdom(?!inal wall)|\brp\b|mesenter|periton|visceral|stomach|gastric|intestin|bowel|colon|rectum|liver|hepatic|kidney|renal|pancrea|spleen|vena cava"),
    ("genital", r"uter|cervix|ovar|vagin|vulva|prostat|testi|genitour|bladder|spermatic|endometri"), ("mama", r"breast|mama\b"),
    ("torax", r"lung|pulmon|mediastin|heart|cardiac|pleura|atrium|pericard|intrathoracic"),
    ("tronco_pared", r"trunk|tronco|chest wall|thora(?:x|cic wall)|abdominal wall|\bback\b|\btorso\b|spine|sacr|vertebr|axial|pelvi[sc]|scapula|\brib|sternum|buttock|clavic"),
    ("extremidad_superior", r"upper[- ]?(?:extremit|limb|arm)|humer|forearm|\bhand\b|shoulder|elbow|wrist|\barm\b|axilla|radius|ulna|finger|extremidad(?:es)? superior|miembros? superior|antebrazo|brazo|hombro|mano\b"),
    ("extremidad_inferior", r"lower[- ]?(?:extremit|limb|leg)|thigh|femur|femoral|tibia|fibula|\bleg\b|\bfoot\b|knee|ankle|calf|\bhip\b|groin|popliteal|calcane|extremidad(?:es)? inferior|miembros? inferior|muslo|pierna|rodilla|\bpie\b"),
    ("extremidad", r"extremit|extremidad|\blimbs?\b|appendicular"),
]]
_SI = re.compile(r"^(?:yes|s[íi]|present[ea]?|presence|positiv[eo]s?|\+|\(\+\)|done|received|given|performed|1 ?= ?yes|y|with|con|presencia|any)\b|^\+$", re.I)
_NO = re.compile(r"^(?:no|none|not|absent|absence|negativ[eo]s?|never|n|without|sin|ausen\w+|0 ?= ?no|n0|m0)\b|^[-−–]$|no recibi", re.I)
_DESC = re.compile(r"unknown|missing|n/a\b|not (?:available|reported|stated|applicable|specified|recorded)|^nx|^tx|^rx|desconocid|no[_ ]consta|unclear|undetermined|unstaged|unspecified", re.I)
NUM = r"\d+(?:[.,·]\d+)?"


def num(t):
    m = re.search(r"-?" + NUM, (t or "").replace("−", "-").replace("–", "-"))
    return float(m.group().replace(",", ".").replace("·", ".")) if m else None


def _uno(tabla, t):
    v = [k for k, p in tabla if p.search(t)]
    return v


def histologia(t):
    v = _uno(_H, t)
    if not v or re.search(r"\b(?:and|or|vs\.?|otr|other|non[- ]|no[- ]|except|y|e|/)\b", re.sub(r"\([^)]*\)|and round|/round", "", t), re.I) and len(v) > 1:
        return None
    return None if re.search(r"^(?:non|no|not|other|others|otr)\b|excl|except", t.strip(), re.I) else v[0]


def localizacion(t):
    if _DESC.search(t) or re.match(r"\s*(?:non|no|not|other|otr)", t, re.I):
        return None
    v = _uno(_L, t)
    if "extremidad" in v and ("extremidad_superior" in v or "extremidad_inferior" in v):
        v.remove("extremidad")
    if set(v) == {"extremidad_superior", "extremidad_inferior"}:
        return "extremidad"
    return v[0] if len(v) == 1 else None


def sexo(t):
    t = t.lower().strip()
    if re.match(r"(?:fe?male sex: )?(?:f|w|females?|women|woman|girls?|mujer(?:es)?|femenin[oa]|sexo femenino)\b", t):
        return "mujer"
    return "hombre" if re.match(r"(?:m|males?|men|man|boys?|hombres?|varon(?:es)?|varón|masculin[oa]|sexo masculino)\b", t) else None


_ROM = {"iv": 4, "iii": 3, "ii": 2, "i": 1}


def orden(t):
    """Media de los niveles ordinales citados: «III/IV» -> 3,5; «G2-3» -> 2,5; «T2b» -> 2. None si no hay."""
    t = t.translate({0x2160: "i", 0x2161: "ii", 0x2162: "iii", 0x2163: "iv", 0x2170: "i", 0x2171: "ii", 0x2172: "iii", 0x2173: "iv"})
    t = re.sub(r"\(.*?\)|(?:fnclcc|ajcc|enneking|figo|ecog|grades?|grado|stages?|estadio|score|ps|p|c)\b", " ", t.lower())
    if _DESC.search(t):
        return None
    v = [_ROM[x] for x in re.findall(r"\b(iv|iii|ii|i)(?=[abc]?\d?\b)", t)] or [int(x) for x in re.findall(r"(?<![\d.])([0-5])(?![\d.%])", t)]
    if v and re.search(r"[≥⩾>]|\+", t) and len(v) == 1:
        return v[0] + .5
    return sum(v) / len(v) if v else None


def grado(t):
    s = t.lower()
    if _DESC.search(s):
        return None
    if re.search(r"high|alto|poor(?:ly)?|undiff|indiferenciado|pobre", s) and not re.search(r"low|intermed|moder|bajo", s):
        return 3.0
    if re.search(r"\blow|bajo|well|bien dif", s) and not re.search(r"high|intermed|moder|alto", s):
        return 1.0
    if re.search(r"intermed|moderat", s) and not re.search(r"high|low|poor|well", s):
        return 2.0
    return orden(s)


def margen(t):
    s = t.lower()
    if _DESC.search(s):
        return None
    if re.search(r"\br2\b", s) and not re.search(r"\br[01]\b|1/2", s):
        return "r2"
    if re.search(r"r1|r2|positiv|involved|intralesional|afectad|incomplete", s) and not re.search(r"r0|negativ|wide|clear|non", s):
        return "positivo"
    if re.search(r"r0|negativ|clear|free|wide|libre|radical|^complete", s) and not re.search(r"r1|r2|positiv|marginal|non|intra", s):
        return "negativo"
    return None


def extension(t):
    s = t.lower()
    if _DESC.search(s):
        return None
    if re.search(r"^(?:non|no|sin|without)\b.*meta|locali[sz]ed|localizad|^local\b|^m0", s) and not re.search(r"region|advanced", s):
        return "localizado"
    if re.search(r"distant|metast|dissemin|disemin|^m1|a distancia", s) and not re.search(r"region|local", s):
        return "metastasico"
    return "regional" if re.search(r"region", s) and not re.search(r"distant|local", s) else None


def raza(t):
    s = t.lower()
    if re.search(r"non|other|unknown|/|hispan|otr", s):
        return None
    return "negra" if re.search(r"black|african|negr", s) else "blanca" if re.search(r"white|caucas|blanc", s) else "asiatica" if re.search(r"asian|chinese|asi[áa]t", s) else None


def si_no(t):
    s = t.strip()
    return None if _DESC.search(s) else "no" if _NO.search(s) else "si" if _SI.search(s) else None


_TTO = {"radioterapia": r"radio(?:therapy|terapia)|radiation|\ba?x?rtx?\b|\bport\b|irradiat", "quimioterapia": r"chemo|quimio|\bctx\b|\bct\b|\bcx\b", "cirugia": r"surg|cirug|resect|resecc|operat"}


def tratado(t, cual=""):
    """Para «recibe_*»: reconoce también «surgery + chemotherapy» frente a «surgery only». «No/unknown» (registros) cuenta como no."""
    s = t.lower().strip()
    if re.match(r"(?:no|none)\s*(?:/|or|and)\s*unk\w*$|unk\w*\s*/\s*(?:no|none)$", s):
        return "no"
    if cual and not _DESC.search(s) and re.search(_TTO[cual], s) and not re.search(r"\bno[nt]?\b|\bsin\b|without|alone|only|sola|solo|before|recommend|\bvs\b|re-?irrad", s):
        return "si"
    if _DESC.search(s):
        return None
    if _NO.search(s) or re.search(r"\b(?:alone|only|sola|solo)\b|no (?:rt|radio|chemo|ct|surg)", s):
        return "no"
    if _SI.search(s) or re.search(r"^(?:adjuvant |neoadjuvant |preoperative |postoperative |with )?(?:chemo(?:therapy)?|radio(?:therapy)?|radiation(?: therapy)?|rt|ct|surgery|quimioterapia|radioterapia|cirug[íi]a)(?: given| performed)?$", s):
        return "si"
    return None


def intervalo(t):
    """«>5 cm» -> (5, inf); «5–10» -> (5, 10); «high» -> (1, inf) relativo. None si no es un corte."""
    s = (t or "").lower().replace("−", "-").replace("–", "-").replace("—", "-").replace("⩾", "≥").replace("⩽", "≤").replace(">=", "≥").replace("<=", "≤").replace("≧", "≥").replace("≦", "≤").replace("·", ".")
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = re.sub(r"/\d+ ?hpf|10\^\d+|per \d+.*|cm\^?\d?|mm\^?\d?|kg/m\^?2", " ", s)
    if _DESC.search(s) or re.search(r"\bvs\b|versus", s):
        return None
    m = re.search(rf"[≥>]\s*({NUM})\D{{0,12}}(?:[≤<]|-|to|a)\s*({NUM})", s) or re.search(rf"({NUM})\s*(?:years|y|cm)?\s*(?:-|to|a)\s*[≤<]?\s*({NUM})", s)
    if m:
        a, b = (float(x.replace(",", ".")) for x in m.groups())
        return (a, b) if a < b else None
    m = re.search(rf"(≥|>|<|≤|more than|less than|over|under|older than|younger than)\s*=?\s*({NUM})", s)
    if m:
        v = float(m.group(2).replace(",", "."))
        return (v, math.inf) if m.group(1) in ("≥", ">", "more than", "over", "older than") else (-math.inf, v)
    m = re.search(rf"({NUM})\D{{0,10}}(?:\+|or (?:more|older)|and (?:older|above)|o más)", s)
    return (float(m.group(1).replace(",", ".")), math.inf) if m else None


def respuesta(t):
    """Respuesta histológica: "buena" (≥90 % de necrosis o <10 % viable) o "mala"."""
    s = t.lower()
    if _DESC.search(s):
        return None
    if re.search(r"poor|unfavou?rable|\bbad\b|mala|<\s*90 ?%|[≤]\s*90 ?%|^pr$", s) and not re.search(r"good|(?<!un)favou?rable", s):
        return "mala"
    return "buena" if re.search(r"good|favou?rable|buena|(?:≥|>=|>)\s*90 ?%|^gr$", s) and not re.search("poor|bad", s) else None


def amputacion(t):
    s = t.lower()
    a, b = bool(re.search(r"amputa", s)), bool(re.search(r"limb[- ]?(?:salvage|sparing)|salvaged|conservador", s))
    return "si" if a and not b and not re.search(r"\bno\b|non|rotation", s) else "no" if b and not a else None


def alto_bajo(t):
    s = (t or "").lower()
    if re.search(r"\b(?:high|higher|elevated|raised|increased|abnormal|large|larger|old|older|elderly|alto|elevad[oa])\b", s) and not re.search(r"low|normal\b(?<!abnormal)", s):
        return 1
    return -1 if re.search(r"\b(?:low|lower|normal|small|smaller|young|younger|bajo|not raised)\b", s) else None


def mayor(cat, ref):
    """+1 si la categoría es de valores más altos que la referencia, -1 al revés, None si no se sabe."""
    a, b = intervalo(cat), intervalo(ref)
    if a and b:
        return 1 if a[0] >= b[1] - 1e-9 or a[1] == math.inf and b[0] == -math.inf else -1 if a[1] <= b[0] + 1e-9 or b[1] == math.inf and a[0] == -math.inf else None
    if a and not (ref or "").strip():
        return 1 if a[1] == math.inf else -1 if a[0] == -math.inf else None
    x, y = alto_bajo(cat), alto_bajo(ref)
    return x if x and (y == -x or not (ref or "").strip()) else None


@functools.lru_cache(None)
def reservado(pmcid):
    """20 % de los artículos apartados para validar; no se usan para estimar nada."""
    import hashlib
    return int(hashlib.sha1(("reserva-" + pmcid).encode()).hexdigest(), 16) % 5 == 0


REGISTRO = [("SEER", re.compile(r"\bseer\b|surveillance,? epidemiology", re.I)), ("NCDB", re.compile(r"\bncdb\b|national cancer data", re.I))]


def registro(d):
    """«SEER», «NCDB» o "": los estudios sobre el mismo registro repiten pacientes y cuentan como uno."""
    t = d["extraccion"]["fuente_registro"] + " " + d["titulo"]
    return next((k for k, p in REGISTRO if p.search(t)), "")
