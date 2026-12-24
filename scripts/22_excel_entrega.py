# -*- coding: utf-8 -*-
"""entrega_oncologia/sarcoma_dataset_full.xlsx, todo en inglés: README, Dataset (todas las filas), Variables, Units y Articles.

La hoja grande se escribe directamente en XML, solo con las celdas que tienen dato: 350.000 filas por 480 columnas no caben de otra forma.
"""
import collections as c, csv, gzip, importlib.util, os, re, sys, zipfile
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as letra
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAL, DAT = os.path.join(RAIZ, "entrega_oncologia"), os.path.join(RAIZ, "salida", "dataset")
_s = importlib.util.spec_from_file_location("s17", os.path.join(RAIZ, "scripts", "17_generar_estudios.py"))
E17 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(E17)
sys.path.insert(0, os.path.join(RAIZ, "src"))
import ingles as I                                         # noqa: E402
DISENO = {"estudios": "study", "casos": "case report", "sin_cruce": "other"}

def lee(*r):
    with open(os.path.join(*r), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


NUM = re.compile(r"-?(?:0|[1-9]\d{0,14})(?:\.\d+)?(?:e[+-]?\d+)?")
MALO = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def main():
    csv.field_size_limit(10 ** 7)
    n, lleno, por = 0, c.Counter(), c.Counter()
    with gzip.open(os.path.join(DAT, "dataset.csv.gz"), "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        cab = next(r)
        ip = cab.index("pmcid")
        for x in r:
            n += 1
            por[x[ip]] += 1
            lleno.update(i for i, v in enumerate(x) if v)
    k = len(E17.FIJAS)
    orden = list(range(k)) + sorted((i for i in range(k, len(cab)) if lleno[i]), key=lambda i: -lleno[i])
    let = {i: letra(j + 1) for j, i in enumerate(orden)}
    texto = {cab.index(q) for q in ("id", "pmcid", "paciente_origen")}
    wb = Workbook()
    h = wb.active
    h.title = "README"
    for a, b in [("Synthetic sarcoma dataset", ""), ("Version", "1, 24 Dec 2026. First part: comparison with SEER and with a hospital registry is pending"), ("", ""),
                 ("What it is", f"{n:,} rows generated from {len(por):,} published articles. Each row represents one diagnosis."),
                 ("What it is not", "It is not a patient registry. It must not be used to decide treatments or to estimate whether a treatment works."),
                 ("Published cases", "The 8,261 \"published_case\" rows are real published cases. The center was removed and dates were reduced to the year. Do not attempt to identify anyone."), ("", ""),
                 ("Empty cell", "The article does not report that item. It does not mean \"no\" or \"normal\"."),
                 ("Note 1", "To compare histologies, first exclude the rows whose histology_linked value starts with \"no\"."), ("Note 2", "Categories keep the wording of each article. Columns ending in _norm use common categories."),
                 ("Note 3", "Units of the same variable change between articles: see the \"Units\" sheet."), ("Note 4", "Prognostic factors are more weakly associated with survival than in the literature, because relationships an article does not report were not added."),
                 ("Note 5", "Part of the text was translated into English automatically. The source article is given in the pmcid column."), ("", ""),
                 ("Sheets", "Dataset · Variables (what each column is and how many rows have it) · Units · Articles (sources, with their license)"), ("License", "When reusing it, cite the source articles. \"non_commercial\" rows do not allow commercial use.")]:
        h.append([a, b])
    h["A1"].font = Font(bold=True, size=16)
    for q in h["A"][1:]:
        q.font, q.alignment = Font(bold=True), Alignment(vertical="top")
    for q in h["B"]:
        q.alignment = Alignment(wrap_text=True, vertical="top")
    h.column_dimensions["A"].width, h.column_dimensions["B"].width = 20, 110
    wb.create_sheet("Dataset").append(["x"])
    dic = {r["variable"]: r for r in lee(RAIZ, "config", "variables_finales.csv")}
    tipo = {"diccionario": "initial dictionary", "nueva": "added from the articles"}
    fic = {}
    with open(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            fic[r["pmcid"]] = r
    uni = [["study", r["pmcid"], "", I.COL[r["variable"]], I.texto(r["unidad"])] for r in lee(DAT, "unidades.csv") if r["unidad"]] + [["case", r["pmcid"], r["paciente"], I.COL[r["variable"]], I.texto(r["unidad"])] for r in lee(DAT, "unidades_casos.csv")]
    hojas = [("Variables", ["column", "description", "origin", "rows_with_data", "pct_of_rows", "articles_reporting_it"], [[I.COL[cab[i]], I.DEF[cab[i]], "control" if i < k else tipo[dic[cab[i]]["tipo"]], lleno[i], round(100 * lleno[i] / n, 1), int(dic[cab[i]]["articulos"]) if cab[i] in dic else ""] for i in orden], (34, 90, 26, 15, 12, 20)),
             ("Units", ["type", "pmcid", "patient", "variable", "unit"], uni, (10, 15, 12, 34, 30)),
             ("Articles", ["pmcid", "title", "year", "design", "license", "rows", "doi"], [[p, fic[p]["titulo"], int(fic[p]["anio"]), DISENO[fic[p]["diseno"]], fic[p]["licencia_xml"] or fic[p]["licencia_pmc"], por[p], fic[p]["doi"]] for p in sorted(por, key=lambda p: -por[p])], (15, 100, 8, 12, 14, 8, 32))]
    for nom, cb, fil, an in hojas:
        s = wb.create_sheet(nom)
        for x in [cb] + fil:
            s.append([MALO.sub("", y) if isinstance(y, str) else y for y in x])
        for q in s[1]:
            q.font, q.fill, q.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78"), Alignment(wrap_text=True, vertical="center")
        for i, a in enumerate(an):
            s.column_dimensions[letra(i + 1)].width = a
        s.freeze_panes, s.auto_filter.ref = "B2", s.dimensions
        for fila in s.iter_rows():
            for q in fila:
                if q.data_type == "f":
                    q.data_type = "s"
        if nom == "Variables":
            for q in s["B"][1:]:
                q.alignment = Alignment(wrap_text=True, vertical="top")
        estilo = s["A1"]._style.xfId, s["A1"].style_id
    tmp, fin = os.path.join(SAL, "_tmp.xlsx"), os.path.join(SAL, "sarcoma_dataset_full.xlsx")
    wb.save(tmp)
    es = estilo[1]
    with zipfile.ZipFile(tmp) as zi, zipfile.ZipFile(fin, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zo:
        for it in zi.namelist():
            if it != "xl/worksheets/sheet2.xml":
                zo.writestr(it, zi.read(it))
        with zo.open("xl/worksheets/sheet2.xml", "w", force_zip64=True) as o, gzip.open(os.path.join(DAT, "dataset.csv.gz"), "rt", encoding="utf-8", newline="") as f:
            r = csv.reader(f)
            next(r)
            ult = letra(len(orden))
            o.write(('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                     f'<dimension ref="A1:{ult}{n + 1}"/><sheetViews><sheetView workbookViewId="0"><pane xSplit="1" ySplit="1" topLeftCell="B2" activePane="bottomRight" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
                     f'<cols><col min="1" max="2" width="24" customWidth="1"/><col min="3" max="{len(orden)}" width="20" customWidth="1"/></cols><sheetData><row r="1" ht="30" customHeight="1">'
                     + "".join(f'<c r="{let[i]}1" s="{es}" t="inlineStr"><is><t>{escape(I.COL[cab[i]])}</t></is></c>' for i in orden) + "</row>").encode())
            buf = []
            for j, x in enumerate(r, 2):
                q = []
                for i in orden:
                    v = x[i]
                    if v:
                        if i not in texto and NUM.fullmatch(v):
                            q.append(f'<c r="{let[i]}{j}"><v>{v}</v></c>')
                        else:
                            q.append(f'<c r="{let[i]}{j}" t="inlineStr"><is><t xml:space="preserve">{escape(MALO.sub("", I.valor(cab[i], v)))}</t></is></c>')
                buf.append(f'<row r="{j}">{"".join(q)}</row>')
                if len(buf) >= 2000:
                    o.write("".join(buf).encode())
                    buf = []
            o.write(("".join(buf) + f'</sheetData><autoFilter ref="A1:{ult}{n + 1}"/></worksheet>').encode())
    os.remove(tmp)
    print(n, "filas", len(orden), "columnas |", round(os.path.getsize(fin) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
