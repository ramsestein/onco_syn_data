# -*- coding: utf-8 -*-
"""Lista de la purga para revisar en Excel: results/lista_variables.xlsx, y la purga en sí:
config/variables_finales.csv, las únicas que usan los pasos siguientes. No se borra ningún dato extraído.

Lee results/recuento_variables.csv (ya con los nombres unidos) y el recuento sin unir, para los ejemplos de las uniones dudosas.
"""
import csv, os, sys
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORTE = 20
sys.path.insert(0, os.path.join(RAIZ, "src"))
import unificar as U                                       # noqa: E402


def lee(*p):
    with open(os.path.join(RAIZ, *p), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


r, antes = lee("results", "recuento_variables.csv"), {x["variable"]: x for x in lee("salida", "corpus", "recuento_sin_unir.csv")}
con = [x for x in r if x["tipo"] in ("diccionario", "nueva", "desenlace")]
libre = [x for x in con if x["definicion"].startswith(("TEXTO", "GRUPO"))]
resto = [x for x in con if x not in libre]
queda, fuera = [x for x in resto if x["pasa_corte"] == "si"], [x for x in resto if x["pasa_corte"] == "no"]
sin = sorted(set(U.F.canonicas()) - {x["variable"] for x in r})
fila = lambda x: [x["variable"], x["definicion"], int(x["articulos"]), int(x["estudios"]), int(x["casos"])]
wb = Workbook()


def hoja(t, cab, filas, anchos, lista=None):
    h = wb.create_sheet(t)
    h.append(cab)
    for f in filas:
        h.append(f)
    for c in h[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
    for i, a in enumerate(anchos):
        h.column_dimensions[chr(65 + i)].width = a
    for f in h.iter_rows():
        for c in f:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    h.freeze_panes, h.auto_filter.ref = "B2", h.dimensions
    if lista:
        dv = DataValidation(type="list", formula1=f'"{lista}"', allow_blank=True)
        h.add_data_validation(dv)
        k = chr(64 + len(cab))
        dv.add(f"{k}2:{k}{h.max_row}")
    return h


C = ["Variable", "Qué es", "Artículos", "Estudios", "Casos"]
hoja("Se quedan", C + ["Base", "¿Cambio?"], [fila(x) + ["Desenlace" if x["tipo"] == "desenlace" else "Estudios" if int(x["estudios"]) >= CORTE else
     "Sobre todo casos: menos fiable", ""] for x in queda], (32, 60, 11, 11, 11, 30, 14), "Quitar")
hoja("Se quitan", C + ["¿Cambio?"], [fila(x) + [""] for x in fuera] + [[v, U.F.canonicas()[v], 0, 0, 0, ""] for v in sin], (32, 60, 11, 11, 11, 14), "Conservar")
hoja("No son columnas", C + ["Motivo", "¿Cambio?"], [[x["variable"], x["definicion"].split(": ", 1)[1].capitalize()] + fila(x)[2:] +
     ["Texto libre" if x["definicion"].startswith("TEXTO") else "Porcentaje de un grupo", ""] for x in libre], (32, 60, 11, 11, 11, 24, 14), "Conservar")
dud = sorted(((n, *t) for n, t in U.tabla()[0].items() if t[3] == "dudosa"), key=lambda x: -int(antes.get(x[0], {"articulos": 0})["articulos"]))
hoja("Uniones por validar", ["Nombre", "¿Es lo mismo que…?", "Qué es", "Detalle que se conserva", "Artículos", "Cómo aparece en los artículos", "¿Correcto?"],
     [[n, o, U.F.canonicas().get(o) or U.tabla()[1].get(o, ""), d, int(antes.get(n, {"articulos": 0})["articulos"]), antes.get(n, {"ejemplos": ""})["ejemplos"], ""]
      for n, o, d, _, _ in dud], (30, 30, 45, 26, 11, 60, 13), "Sí,No,Duda")
with open(os.path.join(RAIZ, "config", "variables_finales.csv"), "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["variable", "tipo", "definicion", "articulos", "estudios", "casos", "base"])
    w.writerows([x["variable"], x["tipo"], x["definicion"], x["articulos"], x["estudios"], x["casos"],
                 "estudios" if int(x["estudios"]) >= CORTE else "casos"] for x in queda)
del wb["Sheet"]
wb.save(os.path.join(RAIZ, "results", "lista_variables.xlsx"))
print("quedan", len(queda), "(desenlaces", sum(x["tipo"] == "desenlace" for x in queda), ") | base estudios", sum(int(x["estudios"]) >= CORTE and x["tipo"] != "desenlace" for x in queda),
      "| se quitan", len(fuera) + len(sin), "| texto/grupo", len(libre), "| dudosas", len(dud), "| sueltos", sum(x["tipo"] == "fuera_del_diccionario" for x in r),
      "max", max(int(x["articulos"]) for x in r if x["tipo"] == "fuera_del_diccionario"))
