# -*- coding: utf-8 -*-
"""Une los nombres de variable que significan lo mismo. No toca la extracción: se aplica al leerla.

unir(nombre) -> (oficial, detalle, unidad, seguridad). El detalle se guarda en «nivel» para no perder granularidad.
seguridad: "segura", "dudosa" (la valida un clínico) o "regla" (por el comienzo del nombre).
"""
import functools, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import formato as F                                        # noqa: E402
RUTA = os.path.join(F.RAIZ, "config", "unificacion.txt")
REGLAS = [(re.compile(p), o) for p, o in [
    (r"^antecedentes?_familiar(?:es)?_(.+)", "antecedentes_familiares"),
    (r"^antecedentes?_quirurgicos?_(.+)", "antecedentes_quirurgicos"),
    (r"^hallazgo_(?:endoscop\w*|gastroscop\w*|histeroscop\w*|laringoscop\w*|nasoendoscop\w*|esofagogastro\w*)()$", "hallazgo_endoscopico"),
    (r"^hallazgo_(rm|tc|pet|pet_tc|ecograf\w*|radiograf\w*|mamograf\w*|ecocardiogra\w*|radiologic\w*|gammagraf\w*|angiogra\w*)$", "hallazgo_imagen"),
    (r"^hallazgo_(histologico|histopatologico|patologico|anatomopatologico)$", "hallazgo_microscopico"),
    (r"^ihq_(.+)", "ihq"), (r"^mutacion_(?!genica)(.+)", "mutacion_genica"), (r"^fusion_(?!genica|imagen)(.+)", "fusion_genica"),
    (r"^reordenamiento_(?!genico|tcr|ig|b$)(.+)", "reordenamiento_genico"), (r"^amplificacion_(?!genica|pcr|fold)(.+)", "amplificacion_genica"),
    (r"^motivo_no_(?!tratamiento$|matched$)(.+)", "motivo_no_recibir"), (r"^rechazo_(?!injerto|trasplante|agudo|cronico|alimento|tratamiento$)(.+)", "rechazo_tratamiento"),
    (r"^derivacion_(?!cardiopulmonar|ventriculo\w*|urinaria|biliar|intestinal)(.+)", "derivacion"),
    (r"^transfusion_(.+)", "transfusion"), (r"^toxicidad_(?!persistente)(.+)", "tipo_toxicidad"),
    (r"^eventos?_adversos?_(.+)", "tipo_toxicidad"), (r"^fecha_(.+)", "fecha_evento"),
    (r"^sintomas?_(no_presentes?|ausentes?.+|negad[oa]s?.+)$", "sintoma_ausente"),
    (r"^sintomas?_(durante_(?:trat|quim|radio).+|recaida|recurrente|evoluti?v?[oc].*|posterior.*|post\w+.*|tratamiento.*)$", "sintoma_seguimiento"),
    (r"^sintomas?_(?!seguimiento|ausente|debut)(.+)", "sintoma")]]
# Análisis que la extracción dejó en «otra_analitica» y tienen variable propia: se busca el nombre completo, no un trozo.
ANALISIS = {k: re.compile(r"^(?:serum |plasma |blood |peripheral |absolute |elevated |high |low |initial )*(?:" + p + r")(?: \([^)]*\))?(?: levels?| counts?| concentration| value)?$") for k, p in {
    "leucocitos": r"(?:total )?wbcs?|(?:total )?white (?:blood )?cells?|leu[ck]ocytes?|leucocitos|leu[ck]ocytosis", "hematocrito": r"h(?:a)?ematocrit|hct|hematocrito",
    "eritrocitos": r"rbcs?|red (?:blood )?cells?|erythrocytes?|eritrocitos", "cd4": r"cd4\+?(?: t[- ]?cells?| cells?| lymphocytes?)?",
    "carga_viral_vih": r"hiv(?:-1)?(?: rna)? viral load|hiv(?:-1)? rna", "fibrinogeno": r"fibrinogen|fibrin[óo]geno", "d_dimero": r"d-? ?dimers?|d[íi]mero d",
    "inr": r"inr|pt-inr|international normali[sz]ed ratio", "tiempo_protrombina": r"pt|prothrombin time", "aptt": r"a?ptt|activated partial thromboplastin time|partial thromboplastin time",
    "potasio": r"potassium|potasio", "sodio": r"sodium|sodio", "calcio": r"calcium|calcio", "glucosa": r"glucose|glucosa|glucemia", "urea": r"urea",
    "nitrogeno_ureico": r"bun|(?:blood )?urea nitrogen", "proteinas_totales": r"total proteins?|prote[íi]nas totales", "ggt": r"ggt|gamma[- ]glutamyl ?trans(?:ferase|peptidase)|γ-?gt",
    "vsg": r"esr|erythrocyte sedimentation rate|vsg", "ca125": r"ca[- ]?125|(?:carbohydrate|cancer) antigen[- ]125", "ca19_9": r"ca ?19[-–. ]?9|ca199|(?:carbohydrate|cancer) antigen 19[-–. ]?9",
    "cea": r"cea|carcinoembryonic antigen", "afp": r"afp|(?:alpha|α|alfa)[- ]?f(?:o)?etoprotein(?:a)?", "psa": r"psa|prostate[- ]specific antigen", "ferritina": r"ferritin|ferritina",
    "bilirrubina_directa": r"direct bilirubin", "troponina": r"troponin(?: [it])?", "peptido_natriuretico": r"(?:nt-?pro-?)?bnp", "anemia": r"an(?:a)?emia",
    "neutrofilos": r"neutrophils?|neutr[óo]filos|anc", "neutrofilos_pct": r"neutrophil (?:percentage|ratio|%)|percentage of neutrophils|neutrophils? ?%",
    "linfocitos": r"lymphocytes?|linfocitos|alc", "monocitos": r"monocytes?|monocitos", "eosinofilos": r"eosinophils?|eosin[óo]filos",
    "plaquetas": r"platelets?|plaquetas|plt", "hemoglobina": r"h(?:a)?emoglobin|hemoglobina|hgb|hb", "creatinina": r"creatinine|creatinina", "albumina": r"albumin|alb[úu]mina",
    "cloro": r"chloride|cloro|cl", "acido_urico": r"uric acid|[áa]cido [úu]rico|urate", "fosforo": r"phosph(?:orus|ate)|f[óo]sforo", "procalcitonina": r"procalcitonina?|pct",
    "lactato": r"lactate|lactic acid|lactato", "tsh": r"tsh|thyroid[- ]stimulating hormone|thyrotropin", "il6": r"il-?6|interleukin[- ]6", "igf1": r"igf-?(?:1|i)|insulin-like growth factor[- ](?:1|i)",
    "igf2": r"igf-?(?:2|ii)|insulin-like growth factor[- ](?:2|ii)", "insulina": r"insulina?", "peptido_c": r"c-peptide|p[ée]ptido c", "trigliceridos": r"triglycerides?|triglic[ée]ridos",
    "colesterol_total": r"(?:total )?cholesterol|colesterol(?: total)?", "amilasa": r"amylase|amilasa", "lipasa": r"lipase|lipasa",
    "beta_hcg": r"(?:β|beta)?[- ]?(?:hcg|human chorionic gonadotropin)", "bicarbonato": r"bicarbonate?o?|hco3-?", "ph": r"(?:arterial )?ph", "pao2": r"pa?o2", "paco2": r"pa?co2",
    "acth": r"acth|adrenocorticotropic hormone", "cortisol": r"cortisol", "estradiol": r"o?estradiol|e2", "enolasa_neuronal": r"nse|neuron[- ]specific enolase", "hba1c": r"hba1c|glycated h(?:a)?emoglobin",
    "antigeno_scc": r"scc(?:-?ag)?|squamous cell carcinoma antigen", "he4": r"he-?4|human epididymis protein 4", "anticuerpos_antinucleares": r"ana|antinuclear antibod(?:y|ies)",
    "pancitopenia": r"pancytopenia", "hepatitis_b": r"hbsag|hepatitis b(?: surface antigen| virus)?", "hepatitis_c": r"hepatitis c(?: virus)?|anti-?hcv|hcv", "hemoglobina_corpuscular_media": r"mch|hcm|mean corpuscular h(?:a)?emoglobin",
    "sangre_oculta_heces": r"f(?:a)?ecal occult blood(?: test)?",
    "trombocitopenia": r"thrombocytop(?:a)?enia", "volumen_corpuscular_medio": r"mcv|mean corpuscular volume"}.items()}


LIQUIDO = {"ph", "glucosa", "leucocitos", "neutrofilos", "linfocitos", "albumina", "proteinas_totales", "lactato", "eritrocitos", "amilasa", "cultivo"}
OTRO_LIQUIDO = re.compile(r"urin|pleural|cerebrospinal|\bCSF\b|ascit|synovial|pericardial|cyst fluid|orina", re.I)   # el análisis puede no ser de sangre
PORCENTAJE = {"neutrofilos": "neutrofilos_pct", "linfocitos": "linfocitos_pct"}


@functools.lru_cache(None)
def tabla():
    """(uniones {nombre: (oficial, detalle, unidad, seguridad)}, definiciones de las variables nuevas)"""
    t, nuevas, dic = {}, {}, F.canonicas()
    for n, o in F.sinonimos().items():
        t[n] = (o, "", "", "segura")
    with open(RUTA, encoding="utf-8") as f:
        for l in f:
            if l.startswith("#") or not l.strip():
                continue
            o, de, ns = (x.strip() for x in l.split("|"))
            if de and o in dic or not de and o not in dic or o in nuevas:
                raise ValueError(f"unificacion.txt: definición de más, de menos o repetida en {o}")
            if de:
                nuevas[o] = de
            for x in ns.split():
                n, u, d = re.fullmatch(r"\??([a-z0-9_]+)(?:\[(.+?)\])?(?:@(.+))?", x).groups()
                if n in t or n in dic:
                    raise ValueError(f"unificacion.txt: {n} repetido o ya está en el diccionario")
                t[n] = (o, (d or "").replace("_", " "), u or "", "dudosa" if x[0] == "?" else "segura")
    malos = [n for n in t if n in nuevas] + [o for o, *_ in t.values() if o not in dic and o not in nuevas]
    if malos:
        raise ValueError(f"unificacion.txt: cadenas o destinos desconocidos: {malos}")
    return t, nuevas


@functools.lru_cache(None)
def unir(nombre):
    t, nuevas = tabla()
    if nombre in t:
        return t[nombre]
    if nombre in nuevas or nombre in F.canonicas():
        return nombre, "", "", "oficial"
    for p, o in REGLAS:
        m = p.search(nombre)
        if m:
            return o, m.group(1).replace("_", " "), "", "regla"
    return nombre, "", "", "suelta"


def dato(v):
    """Copia del dato con el nombre unido; guarda el original en «variable_original»."""
    o, d, u, _ = unir(v["variable"])
    if o == "otra_analitica" and not d:
        for x in (v["nivel"], v["etiqueta"]):
            k = next((k for k, p in ANALISIS.items() if x and p.search(x.lower().strip())), None)
            if k and not (k in LIQUIDO and OTRO_LIQUIDO.search(v.get("cita", ""))):
                o = k
            if k:
                break
            if x:
                break
    if o in PORCENTAJE and (v["unidad"] or "").strip() == "%":
        o = PORCENTAJE[o]
    r = {**v, "variable": o, "variable_original": v["variable"]}
    if d:
        r["nivel"] = f"{d}: {v['nivel']}" if v["nivel"] else d
    if u and not v["unidad"]:
        r["unidad"] = u
    return r
