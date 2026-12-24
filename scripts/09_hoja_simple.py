# -*- coding: utf-8 -*-
"""Hoja de revisión simple: Correcto / Incorrecto, con la fuente (párrafo o fila de la tabla) dentro de cada fila.

Lo que no se localiza NO se descarta (ocultaría errores): se incluye con el contexto más amplio disponible y se avisa.
Necesita openpyxl. Uso: 09_hoja_simple.py --tanda 2 [--por-articulo 5]. No sobrescribe una hoja existente.
"""
import argparse, collections, csv, importlib.util, json, os, random, re, sys
from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import articulo as A                                       # noqa: E402
import comprobar as C                                      # noqa: E402
import formato as F                                        # noqa: E402
_s = importlib.util.spec_from_file_location("h6", os.path.join(RAIZ, "scripts", "06_hoja_revision.py"))
H6 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(H6)

DESENLACE = {"os": "Supervivencia global", "dss": "Supervivencia específica por la enfermedad", "pfs": "Supervivencia libre de progresión",
             "dfs_rfs": "Supervivencia libre de enfermedad o de recaída", "efs": "Supervivencia libre de eventos",
             "lrfs": "Supervivencia libre de recaída local (o control local)", "dmfs": "Supervivencia libre de metástasis",
             "seguimiento": "Tiempo de seguimiento", "otro": "Otro desenlace"}
ORIGEN = {"diagnostico": "el diagnóstico", "cirugia": "la cirugía", "inicio_tratamiento": "el inicio del tratamiento",
          "metastasis_o_recaida": "la metástasis o recaída", "aleatorizacion_o_inclusion": "la inclusión en el estudio",
          "otro": "otro momento", "no_consta": "el artículo no lo dice"}
MOMENTO = {"diagnostico": "al diagnóstico", "antes_tratamiento": "antes del tratamiento", "tratamiento": "durante el tratamiento",
           "seguimiento": "durante el seguimiento"}
TUMOR = {"spb": "sarcoma de partes blandas", "oseo": "sarcoma óseo", "ewing": "sarcoma de Ewing", "gist": "GIST", "mixto": "varios tipos de sarcoma"}
FORMATO = {"media_de": "media (desviación típica)", "media_rango": "media (rango)", "mediana_riq": "mediana (rango intercuartílico)",
           "mediana_rango": "mediana (rango)", "media": "media", "mediana": "mediana", "n": "número de pacientes", "pct": "porcentaje",
           "n_pct": "número (porcentaje)"}
FRASE = re.compile(r"(?<=[.;!?])\s+(?=[A-Z(0-9])")
DEFINE = re.compile(r"(defin|calculat|measur|estimat|was the time|from the (date|time|day)|time from|interval (from|between))", re.I)
SUPERV = re.compile(r"surviv|follow-up|progression|\b(OS|DFS|RFS|PFS|EFS|DSS|LRFS|DMFS)\b", re.I)


CORTAS = {"estadio_otro": "Estadio", "estadio_t": "Categoría T", "estadio_n": "Categoría N", "estadio_m": "Categoría M", "grupo_riesgo": "Grupo de riesgo",
          "tipo_toxicidad": "Toxicidad", "grado_ctcae": "Grado de toxicidad", "tamano_cm": "Tamaño del tumor", "grado_otro": "Grado del tumor",
          "edad_otro_momento": "Edad", "edad_diagnostico": "Edad al diagnóstico", "recaida": "Recaída", "antecedentes_medicos": "Enfermedad previa",
          "ihq": "Inmunohistoquímica", "hallazgo_imagen": "Hallazgo en prueba de imagen", "hallazgo_exploracion": "Hallazgo en la exploración",
          "hallazgo_microscopico": "Hallazgo microscópico", "otra_analitica": "Análisis", "metastasis_snc": "Metástasis en el sistema nervioso central",
          "metastasis_pulmonares": "Metástasis pulmonares", "metastasis_oseas": "Metástasis óseas", "metastasis_hepaticas": "Metástasis hepáticas",
          "ano_diagnostico": "Año de diagnóstico", "puntuacion_funcional": "Escala funcional"}
PEGADO = re.compile(r"(?<![A-Za-z])((?:Simple )?Summary|ABSTRACT|Abstract|Background|BACKGROUND|Introduction|Objectives?|OBJECTIVES?|Purpose|Aims?|"
                    r"(?:Patients|Materials) and [Mm]ethods|Methods|METHODS|Results|RESULTS|Conclusions?|CONCLUSIONS?|Case [Pp]resentation)(?=[A-Z][a-z]*\b)|"
                    r"(?<=[.)])((?:Patients|Materials) and [Mm]ethods|Background|Methods|Results|Conclusions?|Case [Pp]resentation)(?=[A-Z])")


def limpio(v):
    return v.replace("_", " ")


def nombre(v, defs):
    return CORTAS.get(v) or re.split(r"[;(]", defs.get(v) or limpio(v).capitalize())[0].strip()


def grupo(g):
    g = re.sub(r"\s*\(n=(\?|no_consta|)\)", "", g).strip()
    m = re.match(r"(.*?)\s*\(n=([^()]*(?:\([^()]*\))?[^()]*)\)$", g)
    if m and C.NUM.findall(m[2]) and C.NUM.findall(m[2])[0] in C.NUM.findall(m[1]):
        return m[1]                             # el número ya está en la descripción
    return f"{m[1]} (n = {m[2]})" if m else g


def afirmacion(f, defs, quien):
    d, t, L = f["bruto"], f["tipo"], []
    L.append(("Pacientes: ", quien))
    if t == "Supervivencia" and "estado_vital" in d:
        L += [("Estado final: ", limpio(d["estado_vital"])), ("Enfermedad: ", limpio(d["enfermedad"]))]
        if d["tiempo"]:
            L += [("Tiempo: ", f"{d['tiempo']} {d['unidad']}"), ("Contado desde: ", ORIGEN[d["origen_tiempo"]])]
    elif t == "Supervivencia":
        que = {"mediana": "mediana", "probabilidad": "porcentaje", "n_eventos": "número de eventos", "otro": ""}[d["formato"]]
        L += [("Dato: ", DESENLACE[d["desenlace"]] + (f", {que}" if que else "") + (f" a {d['tiempo']} {'año' if d['tiempo'] == '1' and d['unidad'] == 'años' else d['unidad']}" if d["tiempo"] else "")),
              ("Valor: ", f["valor"] + (f" {d['unidad']}" if not d["tiempo"] and d["unidad"] not in ("", "%", "no_consta") and d["formato"] in ("mediana", "otro")
                                        and d["unidad"] not in f["valor"] else "")),
              ("Contado desde: ", ORIGEN[d["origen_tiempo"]])]
        if d["desenlace"] == "otro" and d["evento"] not in ("", "no_consta"):
            L.insert(2, ("Qué mide: ", d["evento"]))
    elif t == "Efecto":
        des = DESENLACE.get(d["desenlace"].lower()) or nombre(d["desenlace"], defs)
        L += [("Factor: ", f"{nombre(d['variable'], defs)}: {d['categoria'] or '(sin categoría)'} frente a {d['referencia'] or '(referencia no indicada)'}"),
              ("Efecto sobre: ", des)]
        if d["valor"]:
            L.append(("Valor: ", f["valor"].replace("OTRO ", "")))
        if d["p"]:
            L.append(("p: ", d["p"]))
        if d["ajustado"] != "no_consta":
            L.append(("Análisis: ", "multivariante (ajustado)" if d["ajustado"] == "ajustado" else "univariante (sin ajustar)"))
    elif t == "Relación":
        L += [("Relación entre: ", f"{nombre(d['variable_a'], defs)} y {nombre(d['variable_b'], defs)}")]
        if d["prueba"] not in ("", "no_consta"):
            L.append(("Prueba: ", d["prueba"]))
        if d["valor"]:
            L.append(("Valor: ", d["valor"]))
        if d["p"]:
            L.append(("p: ", d["p"]))
    else:
        de = nombre(d["variable"], defs)
        L.append(("Dato: ", de + (f" — «{d['etiqueta']}»" if d["etiqueta"] else "")))
        if d["nivel"]:
            L.append(("Categoría: ", d["nivel"]))
        L.append(("Valor: ", f["valor"] + (f"   [{FORMATO[d['formato']]}]" if d.get("formato") in FORMATO else "")))
        if d["momento"] in MOMENTO:
            L.append(("Momento: ", MOMENTO[d["momento"]]))
    return L


def frases(p):
    return FRASE.split(p)


def en_texto(cita, art):
    """(sección, frases de alrededor, frase con la cita) o None."""
    c = C.norma(cita).strip(" .")
    if len(c) < 4:
        return None
    for sec, p in [("Título", art["titulo"])] + art["bloques"] + art["figuras"]:
        if c in C.norma(p):
            fr = frases(p)
            for ancho in (1, 2, 3, 4, len(fr)):
                for i in range(len(fr) - ancho + 1):
                    if c in C.norma(" ".join(fr[i:i + ancho])):
                        a, b = max(0, i - 2), min(len(fr), i + ancho + 1)
                        return sec, " ".join(fr[a:b])
            return sec, p
    return None


def cabecera(t):
    n = t.get("n_cab") or 1
    return t["filas"][:n], n


def columnas(t, i):
    fila = t["filas"][i]
    cab, n = cabecera(t)
    cab = [x for x in cab if len({v for v in x if v}) > 1] or cab      # fuera los subtítulos que ocupan toda la fila
    sup = t["filas"][i - 1]
    if i > n and sup[0] == fila[0] and len(sup) == len(fila) and not any(re.match(r"[\d.]+\s*(%|$|\()", x) for x in sup[1:]):
        cab = cab + [[""] + sup[1:]]                                     # cabecera propia de la fila (celda combinada)
    out, antes = [], None
    for j, v in enumerate(fila):
        h = " / ".join(dict.fromkeys(x[j] for x in cab if j < len(x) and x[j]))
        if (h, v) != antes and (v or h):
            out.append((h or f"(columna {j + 1})", v or "—"))
        antes = (h, v)
    return out


def en_tabla(cita, ubic, art, nums):
    """Texto de la fila encontrada como lista de (columna, valor), con la tabla y la sección."""
    u = C.norma(ubic)
    orden = sorted((t for t in art["tablas"] if t["filas"]), key=lambda t: not re.search(re.escape(C.norma(t["label"]).rstrip(".")) + r"(?!\d)", u))
    c = [x.strip() for x in C.norma(cita).split("|") if x.strip()]
    if not c:
        return None
    mejor = (0, None)
    for k, t in enumerate(orden):
        _, n = cabecera(t)
        for i, fila in enumerate(t["filas"][n:], n):
            r = [C.norma(x) for x in fila]
            hay = sum(x in r for x in c) / len(c)
            tn = set(C.NUM.findall(" ".join(r)))
            p = hay * 10 + (3 if nums and nums <= tn else 0) + (2 if r and r[0] == c[0] else 0) + (1 if k == 0 else 0)
            if hay >= .6 and p > mejor[0]:
                mejor = (p, (t, i))
    if not mejor[1]:
        return None
    t, i = mejor[1]
    _, n = cabecera(t)
    sec = ""
    for fila in reversed(t["filas"][n:i]):
        v = {x for x in fila if x}
        if len(v) == 1 or (fila[0] and not any(fila[1:])):
            sec = fila[0] or next(iter(v))
            break
    return t, sec, columnas(t, i)


def negritas(txt, claves):
    """Parte el texto en trozos (negrita, texto) marcando las cifras o citas clave."""
    ks = sorted({k for k in claves if k}, key=len, reverse=True)
    if not ks:
        return [(False, txt)]
    pat = "|".join((r"(?<![\d.])" if k[0].isdigit() else "") + re.escape(k) + (r"(?![\d]|\.\d)" if k[-1].isdigit() else "") for k in ks)
    out, i = [], 0
    for m in re.finditer(pat, txt):
        out += [(False, txt[i:m.start()]), (True, m.group())]
        i = m.end()
    return [x for x in out + [(False, txt[i:])] if x[1]]


def recorta(s, n):
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " […]"


LETRAS = {str(i): w for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                          "seventeen eighteen nineteen twenty".split())}
LETRAS |= {"30": "thirty", "40": "forty", "50": "fifty", "60": "sixty"}


def fuente(f, art):
    """(trozos en formato (negrita, texto), cómo se localizó)."""
    d = f["bruto"]
    vis = " ".join(str(d.get(k, "")) for k in ("valor", "ic95")) + " " + (f["valor"] if f["tipo"] == "Dato" else "") + " " + (d.get("p") or "" if f["tipo"] in ("Efecto", "Relación") else "")
    nums = set(C.NUM.findall(vis))
    T, como = [], "tabla"
    r = en_tabla(d["cita"], d["ubicacion"], art, {C.norma(x) for x in nums}) if "|" in d["cita"] or "tab" in d["ubicacion"].lower() else None
    tx = None if r else en_texto(d["cita"], art)
    if r:
        t, sec, cols = r
        T += [(True, f"{t['label']}. "), (False, recorta(t["caption"], 260) + "\n")]
        if sec:
            T += [(False, "Apartado: "), (True, sec + "\n")]
        # si la fila es muy ancha se conservan la primera columna y las que llevan la cifra, y sus vecinas
        if len(cols) > 16:
            q = {0, 1} | {j + s for j, (_, v) in enumerate(cols) if nums & set(C.NUM.findall(v)) for s in (-1, 0, 1)}
            cols = [x for j, x in enumerate(cols) if j in q]
            T.append((False, "(tabla ancha: solo las columnas cercanas)\n"))
        for h, v in cols:
            T += [(False, f"• {recorta(h, 110)}:  ")] + negritas(recorta(v, 220), nums) + [(False, "\n")]
        if t["pie"]:
            T.append((False, "Notas: " + recorta(t["pie"], 350) + "\n"))
    elif tx:
        como = "texto"
        T += [(True, f"{tx[0]}. "), *negritas(recorta(tx[1], 1500), nums or {d["cita"]}), (False, "\n")]
    else:
        como = "sin localizar"
        T += [(True, "No se ha encontrado el fragmento exacto. "), (False, f"La IA citó: «{recorta(d['cita'], 300)}» ({d['ubicacion']}).\n")]
        u = C.norma(d["ubicacion"])
        t = next((t for t in art["tablas"] if t["filas"] and re.search(re.escape(C.norma(t["label"]).rstrip(".")) + r"(?!\d)", u)), None)
        if t:
            T += [(True, t["label"] + ". "), (False, recorta(t["caption"], 200) + "\n" + recorta("\n".join(" | ".join(x) for x in t["filas"]), 1700) + "\n")]
        else:
            fr = [s for _, p in art["bloques"] for s in frases(p) if nums and nums <= set(C.NUM.findall(s))][:3]
            T += [(False, "Frases del artículo con esa cifra: " if fr else "La cifra no aparece en ninguna frase del artículo.\n")] + (negritas(recorta(" […] ".join(fr), 1200), nums) if fr else [])
    ya = C.norma("".join(x for _, x in T))
    faltan = {n for n in nums if not re.search(r"(?<![\d.])" + re.escape(C.norma(n)) + r"(?!\d|\.\d)", ya)
              and not re.search(rf"\b{LETRAS.get(n, '#')}\b", ya)}
    if faltan:                                 # la cita no lleva la cifra: se muestran los otros sitios donde sale
        val = {C.norma(n) for n in faltan}
        otros = [f"{t['label']}: " + " | ".join(x for x in fila if x) for t in art["tablas"] for fila in t["filas"]
                 if val <= set(C.NUM.findall(C.norma(" ".join(fila))))][:4]
        otros += [s for _, b in art["bloques"] for s in frases(b) if val <= set(C.NUM.findall(C.norma(s)))][:4]
        T += [(True, "\nLa cifra no está en ese fragmento. " + ("Aparece también en:\n" if otros else "Tampoco se ha encontrado en el resto del artículo.\n"))]
        for x in otros:
            T += [(False, "• ")] + negritas(recorta(x, 330), faltan) + [(False, "\n")]
    if f["tipo"] in ("Supervivencia", "Efecto") and "estado_vital" not in d and d.get("origen_tiempo", "no_consta") is not None and \
            (f["tipo"] == "Supervivencia" or d["desenlace"].lower() in DESENLACE):
        ya = "".join(x for _, x in T)
        df = [s for sec, p in art["bloques"] if sec != "Abstract" for s in frases(p)
              if DEFINE.search(s) and SUPERV.search(s) and re.search(r"\b(from|between|until|to the)\b", s) and s not in ya][:3]
        T += [(True, "\nCómo mide el tiempo el artículo: "),
              (False, recorta(" ".join(df), 600) if df else "no se ha encontrado ninguna frase que lo defina.")]
    return T, como


def rico(trozos):
    # Excel no abre el fichero si un trozo es solo un salto de línea: se une al anterior
    junto = []
    for b, s in trozos:
        if junto and s and (junto[-1][0] == b or not s.strip()):
            junto[-1] = (junto[-1][0], junto[-1][1] + s)
        elif s:
            junto.append((b, s))
    out = CellRichText()
    for b, s in junto:
        if s:
            out.append(TextBlock(InlineFont(b=True, sz=10, rFont="Calibri"), s) if b else TextBlock(InlineFont(sz=10, rFont="Calibri"), s))
    return out


def lineas(trozos, ancho):
    return sum(max(1, -(-len(l) // ancho)) for l in "".join(s for _, s in trozos).rstrip("\n").split("\n"))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tanda", type=int, default=2)
    ap.add_argument("--modelo", default="deepseek-flash-low")
    ap.add_argument("--por-articulo", type=int, default=5)
    ap.add_argument("--carpeta", default=os.path.join(RAIZ, "salida", "revision"))
    a = ap.parse_args()
    dst = os.path.join(a.carpeta, f"revision_tanda{a.tanda}.xlsx")
    if os.path.exists(dst):
        sys.exit(f"Ya existe {dst}: bórrala o renómbrala tú si quieres rehacerla.")
    with open(os.path.join(RAIZ, "config", "muestra_revision.csv"), encoding="utf-8") as f:
        muestra = [r for r in csv.DictReader(f) if int(r["tanda"]) == a.tanda]
    defs, filas, cuenta = F.canonicas(), [], collections.Counter()
    for m in muestra:
        art = A.leer(os.path.join(RAIZ, "data", "xml", m["pmcid"] + ".xml"))
        o = H6.cargar(a.modelo, m["pmcid"])
        if o is None:
            sys.exit(f"Falta la extracción de {m['pmcid']}")
        e = o["extraccion"]
        res = next((t for s, t in art["bloques"] if s == "Abstract"), "") or (art["bloques"][0][1] if art["bloques"] else "")
        if e["aplicable"]:
            q = [("Artículo sobre: ", TUMOR.get(e["grupo_tumoral"], limpio(e["grupo_tumoral"]))), ("Diagnósticos: ", recorta(", ".join(e["histologias"]), 300)),
                 ("Edad: ", {"no_consta": "no consta", "pediatrico": "niños", "mixto": "niños y adultos"}.get(e["edad"], e["edad"]))]
        else:
            q = [("Artículo descartado. Motivo: ", recorta(e["motivo_no_aplicable"], 400))]
        filas.append((m, "Artículo", q, [(True, "Título. "), (False, art["titulo"] + "\n"), (True, "Resumen. "), (False, recorta(PEGADO.sub(lambda x: " " + x.group() + ": ", res).strip(), 1900))]))
        cuenta["Artículo"] += 1
        if not e["aplicable"]:
            continue
        fs = C.filas(o, A.texto(art))
        pac = {}
        for p in e.get("pacientes", []):
            v = {d["variable"]: f"{d['valor']} {d['unidad']}".strip() for d in reversed(p["datos"])}
            v = {k: re.sub(r"years?[- ]olds?( años)?|years?( años)?", "años", x).replace("-años", " años").replace("años años", "años") for k, x in v.items()}
            v["sexo"] = {"female": "mujer", "woman": "mujer", "f": "mujer", "girl": "mujer", "male": "varón", "man": "varón", "m": "varón", "boy": "varón"}.get(
                v.get("sexo", "").lower(), v.get("sexo", ""))
            s = [v[k] for k in ("edad_diagnostico", "edad_otro_momento", "sexo") if v.get(k)][:3]
            pac[p["id"]] = f"paciente {p['id'][1:]}" + (f" ({', '.join(s)})" if s else "") if len(e["pacientes"]) > 1 else "el paciente del caso" + (f" ({', '.join(s)})" if s else "")
        for f in H6.muestra_filas(fs, a.por_articulo, m["pmcid"]):
            T, como = fuente(f, art)
            filas.append((m, f["tipo"], afirmacion(f, defs, pac.get(f["grupo"]) or grupo(f["grupo"])), T))
            cuenta[f["tipo"]] += 1
            cuenta["fuente: " + como] += 1
    wb = Workbook()
    wi = wb.active
    wi.title = "Instrucciones"
    N = len(filas)
    for x in ["Revisión: ¿es correcto?", "",
              "En la hoja «Revisión», cada fila tiene a la izquierda lo que ha entendido la IA y a la derecha lo que dice el artículo.",
              "Compara las dos columnas y elige en la columna amarilla. No hace falta abrir el artículo.", "",
              "Correcto: todo lo de la izquierda coincide con el artículo (pacientes, dato y valor).",
              "Incorrecto: algo no coincide, aunque sea una sola cosa. Si puedes, di qué en «Qué falla».",
              "Duda: con lo que se muestra no se puede decidir.", "",
              "En negrita, la cifra que hay que buscar. En las tablas, cada línea es una columna: fíjate en que el valor esté en la de esos pacientes.",
              "En las filas de tipo «Artículo» solo hay que decir si el tumor, los diagnósticos y la edad son los del resumen."]:
        wi.append([x])
        wi.cell(wi.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
    wi.append([None])
    wi.append([f'="Hechas: "&COUNTA(\'Revisión\'!E2:E{N + 1})&" de {N}"'])
    wi.cell(wi.max_row, 1).font = Font(bold=True, size=12)
    wi.column_dimensions["A"].width = 120
    wi["A1"].font = Font(bold=True, size=14)
    ws = wb.create_sheet("Revisión")
    cols = [("Nº", 6), ("Tipo", 13), ("Lo que ha entendido la IA", 52), ("Lo que dice el artículo", 92), ("¿Correcto?", 13), ("Qué falla (opcional)", 32), ("Artículo", 14)]
    ws.append([c for c, _ in cols])
    for i, (_, w) in enumerate(cols, 1):
        ws.column_dimensions["ABCDEFG"[i - 1]].width = w
        ws.cell(1, i).fill, ws.cell(1, i).font = H6.CAB, Font(bold=True, color="FFFFFF")
    for n, (m, tipo, q, T) in enumerate(filas, 1):
        r = n + 1
        q = [(k, v.replace("no_consta", "no consta")) for k, v in q]
        izq = [x for k, v in q for x in ((True, k), (False, v + "\n"))]
        izq[-1] = (False, izq[-1][1].rstrip("\n"))
        T[-1] = (T[-1][0], T[-1][1].rstrip("\n"))
        ws.cell(r, 1, n)
        ws.cell(r, 2, tipo)
        ws.cell(r, 3).value, ws.cell(r, 4).value = rico(izq), rico(T)
        ws.cell(r, 7, m["pmcid"]).hyperlink = f"https://pmc.ncbi.nlm.nih.gov/articles/{m['pmcid']}/"
        ws.cell(r, 7).font = Font(color="0563C1", underline="single")
        ws.cell(r, 5).fill = ws.cell(r, 6).fill = H6.AMA
        ws.cell(r, 5).font = Font(bold=True)
        for i in range(1, 8):
            ws.cell(r, i).alignment = Alignment(wrap_text=True, vertical="top")
        ln = max(lineas(izq, 54), lineas(T, 100))
        cuenta["filas cortadas"] += ln > 30
        ws.row_dimensions[r].height = min(409, 13.5 * ln + 8)
    dv = DataValidation(type="list", formula1='"Correcto,Incorrecto,Duda"', allow_blank=True, showErrorMessage=True)
    ws.add_data_validation(dv)
    dv.add(f"E2:E{N + 1}")
    for v, col in (("Correcto", "D5EBD8"), ("Incorrecto", "F8D7D3"), ("Duda", "FCE8B2")):
        ws.conditional_formatting.add(f"E2:E{N + 1}", FormulaRule(formula=[f'$E2="{v}"'], fill=PatternFill("solid", bgColor=col, fgColor=col)))
    ws.freeze_panes, ws.auto_filter.ref = "A2", f"A1:G{N + 1}"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    wb.save(dst)
    print(f"{len(muestra)} artículos, {N} filas ->", dst, dict(cuenta))


if __name__ == "__main__":
    main()
