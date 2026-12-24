# -*- coding: utf-8 -*-
"""Hoja de revisión clínica en Excel, ciega al modelo: datos al azar de cada extracción, mezclados.

Necesita openpyxl. Uso: 06_hoja_revision.py --tanda 1
Salida: salida/revision/revision_tanda<N>.xlsx y clave_tanda<N>_NO_ENVIAR.csv (qué modelo dio cada dato).
No sobrescribe una hoja existente: podría estar ya rellenada.
"""
import argparse, csv, json, os, random, sys
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import articulo as A                                       # noqa: E402
import comprobar as C                                      # noqa: E402
import formato as F                                        # noqa: E402

VER = ["Correcto", "Valor erróneo", "Grupo erróneo", "Concepto erróneo", "No está"]
CAB, AMA = PatternFill("solid", fgColor="1F3A4D"), PatternFill("solid", fgColor="FFF6D6")
ROJO = PatternFill("solid", fgColor="F8D7D3")


def hoja(wb, nombre, cols, filas, editables, listas):
    ws = wb.create_sheet(nombre)
    ws.append([c for c, _ in cols])
    for f in filas:
        ws.append([None if f.get(c) in ("", None) else f[c] for c, _ in cols])
        for x in ws[ws.max_row]:
            if isinstance(x.value, str):
                x.data_type = "s"          # literal: una cita que empiece por "=" no es una fórmula
    for i, (c, w) in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        ws.cell(1, i).fill, ws.cell(1, i).font = CAB, Font(bold=True, color="FFFFFF")
        for r in range(1, ws.max_row + 1):
            x = ws.cell(r, i)
            x.alignment = Alignment(wrap_text=True, vertical="top")
            if r > 1 and c in editables:
                x.fill = AMA
            if r > 1 and c == "Artículo":
                x.hyperlink = f"https://pmc.ncbi.nlm.nih.gov/articles/{x.value}/"
                x.font = Font(color="0563C1", underline="single")
    for c, op in listas.items():
        dv = DataValidation(type="list", formula1='"' + ",".join(op) + '"', allow_blank=True, showErrorMessage=True)
        ws.add_data_validation(dv)
        L = get_column_letter([k for k, _ in cols].index(c) + 1)
        dv.add(f"{L}2:{L}{max(2, ws.max_row)}")
    ws.freeze_panes, ws.auto_filter.ref = "C2", ws.dimensions
    return ws


def cargar(modelo, pmcid):
    ruta = os.path.join(RAIZ, "salida", "extraccion", F.VERSION, modelo, pmcid + ".json")
    return json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else None


def muestra_filas(fs, n, semilla):
    """n filas al azar repartidas por tipo (dato, supervivencia, efecto, relación), en rueda."""
    azar = random.Random(semilla)
    tipos = {}
    for f in azar.sample(fs, len(fs)):
        tipos.setdefault(f["tipo"], []).append(f)
    out = []
    while len(out) < min(n, len(fs)):
        for k in sorted(tipos):
            if tipos[k] and len(out) < n:
                out.append(tipos[k].pop())
    return out


INSTR = ["Revisión clínica de la extracción", "",
         "Los datos los han extraído dos modelos de IA. No se dice cuál ha dado cada uno, para que no influya en la revisión.",
         "1. Hoja «Datos»: abre el artículo, busca el dato donde indica «Dónde está» y elige un veredicto. Solo columnas amarillas.",
         "2. Hoja «Artículos»: di si las etiquetas (tumor, histología, edad) son correctas y si falta algo importante de las tablas.",
         "3. En supervivencia comprueba desde cuándo se mide, qué cuenta como evento, el grupo de referencia y si está ajustado.", "",
         "Correcto: valor, unidad y grupo coinciden.", "Valor erróneo: el número o la unidad no coinciden.",
         "Grupo erróneo: el número existe, pero es de otra columna o subgrupo.",
         "Concepto erróneo: se ha llamado X a algo que es Y.", "No está: el artículo no lo dice (tampoco si hay que calcularlo).", "",
         "En rojo, los datos con aviso automático. Que no haya aviso NO significa que el dato sea correcto."]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tanda", type=int, default=1)
    ap.add_argument("--modelos", default="deepseek-flash-low", help="uno, o dos separados por comas para compararlos a ciegas")
    ap.add_argument("--por-articulo", type=int, default=10, help="datos al azar por artículo y modelo")
    a = ap.parse_args()
    dos = "," in a.modelos
    carpeta = os.path.join(RAIZ, "salida", "revision")
    dst = os.path.join(carpeta, f"revision_tanda{a.tanda}.xlsx")
    if os.path.exists(dst):
        sys.exit(f"Ya existe {dst}: bórrala o renómbrala tú si quieres rehacerla.")
    with open(os.path.join(RAIZ, "config", "muestra_revision.csv"), encoding="utf-8") as f:
        muestra = [r for r in csv.DictReader(f) if int(r["tanda"]) == a.tanda]
    arts, datos, clave = [], [], []
    for m in muestra:
        art = A.leer(os.path.join(RAIZ, "data", "xml", m["pmcid"] + ".xml"))
        juntos, fila = {}, {"Artículo": m["pmcid"], "Título": m["titulo"], "Año": m["anio"], "Tipo": m["diseno"],
                            "Tablas en imagen": ", ".join(art["tablas_imagen"])}
        orden = a.modelos.split(",")
        random.Random(m["pmcid"]).shuffle(orden)           # A y B cambian de modelo en cada artículo
        for letra, mod in zip("AB", orden):
            o = cargar(mod, m["pmcid"])
            if o is None:
                sys.exit(f"Falta la extracción de {m['pmcid']} con {mod}")
            e = o["extraccion"]
            fila[f"Etiqueta {letra}"] = ("; ".join([e["grupo_tumoral"], ", ".join(e["histologias"]), e["edad"], e["extension"]])
                                         if e["aplicable"] else "NO APLICABLE: " + e["motivo_no_aplicable"])
            clave.append({"dato": f"{m['pmcid']} etiqueta {letra}", "modelos": mod})
            fs = C.filas(o, A.texto(art)) if e["aplicable"] else []
            for f in muestra_filas(fs, a.por_articulo, m["pmcid"]):
                k = (f["tipo"], f["variable"], C.norma(f["valor"]), f["grupo"].rsplit("(n=", 1)[-1], f["detalle"].split(";")[0])
                juntos.setdefault(k, (f, []))[1].append(mod)
        arts.append(fila)
        for f, mods in random.Random(m["pmcid"]).sample(list(juntos.values()), len(juntos)):
            n = len(datos) + 1
            clave.append({"dato": n, "modelos": "+".join(mods)})
            datos.append({"Dato nº": n, "Artículo": m["pmcid"], "Tipo": f["tipo"], "Variable": f["variable"],
                          "Valor extraído": f["valor"], "Grupo o paciente": f["grupo"], "Detalle": f["detalle"],
                          "Cita literal": f["cita"], "Dónde está": f["ubicacion"], "Aviso automático": f["aviso"]})
    wb = Workbook()
    ws = wb.active
    ws.title = "Instrucciones"
    for x in INSTR if dos else [i for i in INSTR if not i.startswith("Los datos los han")]:
        ws.append([x])
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 120
    ws["A1"].font = Font(bold=True, size=14)
    sino = {"¿A correcta?": ["Sí", "No"], "¿B correcta?": ["Sí", "No"]}
    wd = hoja(wb, "Datos", [("Dato nº", 8), ("Artículo", 14), ("Tipo", 14), ("Variable", 26), ("Valor extraído", 24), ("Grupo o paciente", 28),
                            ("Detalle", 44), ("Cita literal", 50), ("Dónde está", 14), ("Aviso automático", 28), ("Veredicto", 18),
                            ("Valor correcto", 24), ("Comentario", 36)],
              datos, {"Veredicto", "Valor correcto", "Comentario"}, {"Veredicto": VER})
    wd.conditional_formatting.add(f"A2:J{len(datos) + 1}", FormulaRule(formula=['LEN($J2)>0'], fill=ROJO))
    b = [("Etiqueta B", 44), ("¿B correcta?", 12)] if dos else []
    if not dos:
        del sino["¿B correcta?"]
    hoja(wb, "Artículos", [("Título", 46), ("Artículo", 14), ("Año", 7), ("Tipo", 10), ("Etiqueta A", 44), ("¿A correcta?", 12), *b,
                           ("Tablas en imagen", 14), ("¿Qué falta?", 40), ("Minutos", 10), ("Comentario", 36)],
         arts, {"¿A correcta?", "¿B correcta?", "¿Qué falta?", "Minutos", "Comentario"}, sino)
    os.makedirs(carpeta, exist_ok=True)
    wb.save(dst)
    if dos:
        with open(os.path.join(carpeta, f"clave_tanda{a.tanda}_NO_ENVIAR.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, ["dato", "modelos"])
            w.writeheader()
            w.writerows(clave)
    print(f"{len(arts)} artículos, {len(datos)} datos, {sum(bool(d['Aviso automático']) for d in datos)} con aviso -> {dst}")


if __name__ == "__main__":
    main()
