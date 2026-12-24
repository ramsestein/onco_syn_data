# -*- coding: utf-8 -*-
"""Tablas de composición y figuras del manuscrito -> results/composicion.json y results/figuras/doc_*.png (español) y *_en.png (inglés, para el README)"""
import collections as c, csv, gzip, json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAL = os.path.join(RAIZ, "results", "figuras")
AZUL, TINTA, GRIS, REJA, CLARO = "#257de0", "#191919", "#666666", "#e7e7e7", "#eaf2fc"
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 9.5, "text.color": TINTA, "axes.labelcolor": TINTA, "xtick.color": GRIS, "ytick.color": GRIS})
mil = lambda n: f"{n:,}".replace(",", ".")                 # noqa: E731


def lee(*r):
    with open(os.path.join(RAIZ, *r), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def composicion():
    csv.field_size_limit(10 ** 7)
    vf = {r["variable"]: r for r in lee("config", "variables_finales.csv") if r["tipo"] != "desenlace"}
    blo = {r["variable"]: r["bloque"] for r in lee("config", "variables_clinicas.csv")}
    G, llen, dec, pais, arts = c.defaultdict(lambda: dict(filas=0, art=set(), hombre=0, sexo=0, os=0, edad=[], menores=0)), c.Counter(), c.Counter(), c.Counter(), c.defaultdict(set)
    nv = []
    with gzip.open(os.path.join(RAIZ, "salida", "dataset", "dataset.csv.gz"), "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        h = next(r)
        ix = {k: i for i, k in enumerate(h)}
        cl = [ix[v] for v in vf if v in ix]
        for x in r:
            g = G[x[ix["grupo_tumoral"]]]
            g["filas"] += 1
            g["art"].add(x[ix["pmcid"]])
            s = x[ix["sexo_norm"]]
            g["sexo"] += bool(s)
            g["hombre"] += s == "hombre"
            g["os"] += bool(x[ix["os_meses"]])
            e = x[ix["edad_diagnostico"]] or x[ix["edad_otro_momento"]]
            if e:
                g["edad"].append(float(e))
            q = [i for i in cl if x[i]]
            llen.update(h[i] for i in q)
            nv.append(len(q))
            pais[x[ix["pais"]]] += 1
    out = dict(grupos={k: dict(filas=g["filas"], articulos=len(g["art"]), hombres=round(100 * g["hombre"] / g["sexo"]) if g["sexo"] else None, os=round(100 * g["os"] / g["filas"]), edad=[round(float(q)) for q in np.percentile(g["edad"], [25, 50, 75])] if g["edad"] else None)
                       for k, g in sorted(G.items(), key=lambda a: -a[1]["filas"])},
               variables_por_fila=[float(q) for q in np.percentile(nv, [25, 50, 75])], llenado={k: round(100 * v / len(nv), 1) for k, v in llen.most_common(45)}, paises=pais.most_common(12))
    B = c.defaultdict(lambda: [0, 0, 0])
    for v, b in blo.items():
        B[b][0] += 1
        B[b][1] += v in vf
    out["bloques"] = B
    out["nuevas"] = [(v, int(r["articulos"])) for v, r in vf.items() if r["tipo"] == "nueva"][:60]
    json.dump(out, open(os.path.join(RAIZ, "results", "composicion.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def limpio(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(length=0)
    ax.set_axisbelow(True)


FLUJO_EN = ([("Downloaded from PubMed Central", "24,172", "15,475 case reports · 8,697 studies"), ("Recognizable ethics statement", "16,868", "10,567 case reports · 6,301 studies"),
             ("License allows derivatives", "13,471", "8,359 case reports · 5,112 studies"), ("With sarcoma patients", "10,320", "6,458 case reports · 3,862 studies"), ("With rows in the dataset", "10,063", "350,495 diagnoses")],
            [("No ethics statement: 6,782", "Unclear ethics: 490", "Retracted: 32"), ("No derivatives (ND): 3,295", "Unknown license: 102"), ("No sarcoma patients", "or no original data: 3,151"), ("Not enough data", "to generate rows: 257")])


def flujo(en=False):
    fig, ax = plt.subplots(figsize=(7, 5.3), dpi=220)
    ax.set_xlim(0, 100), ax.set_ylim(-5, 100), ax.axis("off")
    P = [("Descargados de PubMed Central", "24.172", "15.475 casos clínicos · 8.697 estudios"), ("Con declaración ética reconocible", "16.868", "10.567 casos · 6.301 estudios"),
         ("Con licencia que permite derivados", "13.471", "8.359 casos · 5.112 estudios"), ("Con pacientes de sarcoma", "10.320", "6.458 casos · 3.862 estudios"), ("Con filas en el dataset", "10.063", "350.495 diagnósticos")]
    F = [("Sin declaración ética: 6.782", "Ética dudosa: 490", "Retractados: 32"), ("Sin derivados (ND): 3.295", "Licencia desconocida: 102"), ("Sin pacientes de sarcoma", "o sin datos propios: 3.151"), ("Sin datos suficientes", "para generar filas: 257")]
    if en:
        P, F = FLUJO_EN
    for i, (t, n, d) in enumerate(P):
        y = 88 - i * 21
        ax.add_patch(FancyBboxPatch((1, y - 6), 56, 14, boxstyle="round,pad=0,rounding_size=1.2", fc=CLARO, ec=AZUL, lw=1))
        ax.text(3.5, y + 3.6, t, va="center", weight="bold", fontsize=9.3)
        ax.text(3.5, y - 1.9, d, va="center", color=GRIS, fontsize=8.4)
        ax.text(55, y + 3.6, n, va="center", ha="right", weight="bold", fontsize=11)
        if i < 4:
            ax.annotate("", (29, y - 13), (29, y - 6), arrowprops=dict(arrowstyle="-|>", color=GRIS, lw=1))
            ax.plot([29, 63], [y - 9.5] * 2, color="#bbbbbb", lw=1)
            ax.text(64.5, y - 9.5, "\n".join(F[i]), va="center", fontsize=8.4, linespacing=1.35)
    fig.savefig(os.path.join(SAL, "flow_en.png" if en else "doc_flujo.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def coherencia(en=False):
    T = {"Porcentajes por grupo": "Percentages by group", "Supervivencia por grupo": "Survival by group", "Publicado": "Published", "Generado": "Generated"} if en else {}
    tr = lambda x: T.get(x, x)                              # noqa: E731
    R = lee("results", "comprobacion_generador.csv")
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.75), dpi=220)
    for ax, t, tit, k, r, un in ((axs[0], "categoría en grupo", "Porcentajes por grupo", 100, (0, 100), "%"), (axs[1], "supervivencia en grupo", "Supervivencia por grupo", 100, (0, 100), "%"), (axs[2], "log HR", "Hazard ratio", 1, (-2.5, 2.5), "log HR")):
        a = np.array([[float(x["publicado"]), float(x["generado"])] for x in R if x["tipo"] == t and x["generado"] not in ("", "nan")]) * k
        ax.plot(r, r, color=GRIS, lw=1, zorder=1)
        ax.scatter(a[:, 0], a[:, 1], s=5 if len(a) > 5000 else 8, color=AZUL, alpha=.10 if len(a) > 5000 else .3, lw=0, zorder=2, rasterized=True)
        ax.set_xlim(r), ax.set_ylim(r), ax.set_aspect("equal")
        limpio(ax)
        ax.set_title(tr(tit), fontsize=9.5, loc="left", weight="bold")
        ax.set_xlabel(f"{tr('Publicado')} ({un})")
        ax.text(.04, .96, f"n = {len(a):,}\nr = {np.corrcoef(a.T)[0, 1]:.2f}" if en else f"n = {mil(len(a))}\nr = {np.corrcoef(a.T)[0, 1]:.2f}".replace("0.", "0,"), transform=ax.transAxes, va="top", fontsize=8.5)
        print(t, len(a), np.corrcoef(a.T)[0, 1], "fuera del eje", int(((a < r[0]) | (a > r[1])).any(1).sum()))
    axs[0].set_ylabel(tr("Generado"))
    fig.tight_layout(w_pad=1.2)
    fig.savefig(os.path.join(SAL, "coherence_en.png" if en else "doc_coherencia.png"), facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    for en in (False, True):
        flujo(en)
        coherencia(en)
    print(json.dumps(composicion(), ensure_ascii=False))
