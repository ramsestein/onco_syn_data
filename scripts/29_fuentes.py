# -*- coding: utf-8 -*-
"""Lista de artículos fuente con su licencia y las filas que aporta cada uno -> results/source_articles.csv (columnas en inglés)"""
import collections, csv, gzip, os
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DISENO, USO = {"estudios": "study", "casos": "case report"}, {"comercial": "commercial", "no_comercial": "non_commercial"}


def main():
    csv.field_size_limit(10 ** 7)
    n = collections.Counter()
    with gzip.open(os.path.join(RAIZ, "salida", "dataset", "dataset.csv.gz"), "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        h = next(r)
        p, l = h.index("pmcid"), h.index("licencia")
        for x in r:
            n[x[p], x[l]] += 1
    with open(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv"), encoding="utf-8") as f:
        A = {r["pmcid"]: r for r in csv.DictReader(f)}
    with open(os.path.join(RAIZ, "results", "source_articles.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["pmcid", "pmid", "doi", "year", "design", "license", "use", "rows", "title"])
        for (q, u), k in sorted(n.items()):
            a = A[q]
            w.writerow([q, a["pmid"], a["doi"], a["anio"], DISENO.get(a["diseno"], "other"), a["licencia_xml"] or a["licencia_pmc"], USO[u], k, a["titulo"]])
    print(len(n), "artículos |", sum(n.values()), "filas |", collections.Counter(u for _, u in n))


if __name__ == "__main__":
    main()
