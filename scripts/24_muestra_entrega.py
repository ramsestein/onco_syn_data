# -*- coding: utf-8 -*-
"""entrega_oncologia/sarcoma_dataset_sample.xlsx: 1.500 filas de estudios y 500 de casos al azar, con las variables más rellenas."""
import collections as c, csv, gzip, importlib.util, os, random
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as letra
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_s = importlib.util.spec_from_file_location("s22", os.path.join(RAIZ, "scripts", "22_excel_entrega.py"))
X = importlib.util.module_from_spec(_s)
_s.loader.exec_module(X)


def main():
    csv.field_size_limit(10 ** 7)
    g, R, v = random.Random(24), {"Studies": [], "Cases": []}, c.Counter()
    tope = {"Studies": 1500, "Cases": 500}
    with gzip.open(os.path.join(X.DAT, "dataset.csv.gz"), "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        cab = next(r)
        it = cab.index("record_type")
        for x in r:
            k = "Studies" if x[it] == "sintetico_de_estudio" else "Cases"
            v[k] += 1
            if len(R[k]) < tope[k]:
                R[k].append(x)
            else:
                j = g.randrange(v[k])
                if j < tope[k]:
                    R[k][j] = x
    n, wb, usadas = len(X.E17.FIJAS), Workbook(), []
    wb.remove(wb.active)
    for k, F in R.items():
        ll = [sum(bool(x[i]) for x in F) for i in range(len(cab))]
        fij = [i for i in range(n) if ll[i]]
        col = fij + sorted((i for i in range(n, len(cab)) if ll[i]), key=lambda i: -ll[i])[:45]
        usadas += [i for i in col if i not in usadas]
        s = wb.create_sheet(k)
        s.append([X.I.COL[cab[i]] for i in col])
        for x in F:
            s.append([(float(x[i]) if X.NUM.fullmatch(x[i]) and cab[i] not in ("id", "pmcid", "paciente_origen") else X.MALO.sub("", X.I.valor(cab[i], x[i]))) if x[i] else None for i in col])
    s = wb.create_sheet("Variables")
    s.append(["column", "description"])
    for i in usadas:
        s.append([X.I.COL[cab[i]], X.I.DEF[cab[i]]])
    for s in wb:
        for q in s[1]:
            q.font, q.fill, q.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78"), Alignment(wrap_text=True, vertical="center")
        for i in range(1, s.max_column + 1):
            s.column_dimensions[letra(i)].width = 22
        s.freeze_panes, s.auto_filter.ref = "B2", s.dimensions
        for fila in s.iter_rows():
            for q in fila:
                if q.data_type == "f":
                    q.data_type = "s"
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 34, 100
    wb.save(os.path.join(X.SAL, "sarcoma_dataset_sample.xlsx"))
    print({k: len(F) for k, F in R.items()}, dict(v), len(usadas))


if __name__ == "__main__":
    main()
