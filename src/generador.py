# -*- coding: utf-8 -*-
"""Genera los pacientes de UN artículo solo con lo que ese artículo publica.

1. Reparte a los pacientes en los grupos del artículo (particiones: brazos, sexo, grado…).
2. Cada variable parte de su distribución y se ajusta por turnos hasta cuadrar con todas las columnas de sus tablas.
3. La supervivencia global sale de sus curvas por grupo y de sus HR (ajustados si los hay).
Lo que no publica queda vacío. Lo que hay que suponer para poder generar se anota en `supuestos`.
"""
import collections as c, importlib.util, math, os, re, sys
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import niveles as N, unificar as U                         # noqa: E402,E401


def _carga(n):
    s = importlib.util.spec_from_file_location("s" + n[:2], os.path.join(RAIZ, "scripts", n + ".py"))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


M, R = _carga("13_efectos_supervivencia"), _carga("14_relaciones_pares")
FALTA = re.compile(r"^\W*(?:unknown|missing|n/?a|not (?:reported|available|known|specified|recorded|stated|evaluable|assess\w*)|unspecified|no[ _](?:consta|disponible|especificad[oa])|desconocid[oa]|data missing|nr|nd|ud|unk|unavailable|sin datos)\b", re.I)
NO_SARCOMA = re.compile(r"healthy|\bsan[oa]s?\b|volunt|benign|(?<!sarco)(?<!carcinosar)\bcarcinoma|adenocarcinoma|melanoma|lymphoma|linfoma|leuk|myeloma|glioma|glioblast|breast cancer|lung cancer|prostate|"
                        r"\blipomas?\b|leiomyomas?\b|leiomiomas?\b|(?<!elasto)(?<!neuro)\bfibromas?\b|schwannoma|neurofibromas?\b|h[ea]mangiomas?\b|giant cell tumou?r of bone|(?:tumou?r|tcg).{0,6}c[eé]lulas gigantes del? hueso|neuroblastoma|wilms|osteochondroma|enchondroma|non-?sarcoma|no sarcoma|normal (?:tissue|bone|muscle)|\bcontroles? san", re.I)
NUCLEO = {"sexo", "histologia_definitiva", "localizacion_principal", "grado_fnclcc", "grado_otro", "grupo_edad", "edad_diagnostico", "tamano_cm", "margenes", "estadio_ajcc", "estadio_otro", "estadio_t", "estadio_n", "estadio_m", "ecog_basal", "profundidad",
          "extension_diagnostico", "raza", "ano_diagnostico", "lateralidad"}
EDAD, TAM = ("edad_diagnostico", "edad_otro_momento"), ("tamano_cm", "tamano_radiologico_cm", "tamano_patologico_cm")
NUMERO = re.compile(r"[-−]?\d+(?:[.,·]\d+)?")
CANON = [("sexo", N.sexo), ("histologia_definitiva", N.histologia), ("localizacion_principal", N.localizacion), ("margenes", N.margen), ("extension_diagnostico", N.extension), ("raza", N.raza), ("grado_otro", N.grado), ("grado_fnclcc", N.grado)]
CANON = dict(CANON)


def sarcoma(t):
    return bool(N.histologia(t)) or not NO_SARCOMA.search(t)


def norma(t):
    t = t.lower().replace("⩾", "≥").replace("⩽", "≤").replace(">=", "≥").replace("<=", "≤")
    return re.sub(r"[\s\-‐–—_]+", " ", re.sub(r"\((?:n ?=.*?|%|years?|cm|años)\)|\b(?:years?|años|yrs?|cm)\b", "", t)).strip(" .:;,")


def nums(t):
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t or "")
    t = re.sub(r"(?<=[\d)])\s*[-–−‐]\s*(?=\d)", " a ", t)
    return [float(x.replace("−", "-").replace(",", ".").replace("·", ".")) for x in NUMERO.findall(t)]


def distribucion(v, formato, unidad, t):
    """-> (centro, dispersión o None, mínimo, máximo) en las unidades comunes."""
    x = nums(re.sub(r"(?i)\b(?:p\d+|iqr|sd|range|q\d)\b", " ", t))
    if not x or formato not in ("media", "mediana", "media_de", "media_rango", "mediana_riq", "mediana_rango"):
        return None
    if v in EDAD:
        x = [R.meses_a_anos(y, unidad or ("months" if re.search("month|mes", t, re.I) else "")) for y in x]
    if v in TAM:
        x = [R.a_cm(y, unidad or ("mm" if "mm" in t else "")) for y in x]
        if None in x:
            return None
    m, s, lo, hi = x[0], None, None, None
    if formato == "media_de" and len(x) > 1:
        s = abs(x[1])
    elif formato.endswith("riq") and len(x) > 1:
        s = abs(x[2] - x[1]) / 1.349 if len(x) > 2 and min(x[1:3]) <= m <= max(x[1:3]) else abs(x[1]) / 1.349 if len(x) == 2 else None
    elif formato.endswith("rango") and len(x) > 2 and min(x[1:3]) <= m <= max(x[1:3]):
        lo, hi = min(x[1:3]), max(x[1:3])
        s = (hi - lo) / 4.5
    if v in EDAD and not 0 <= m <= 100 or v in TAM and not 0 < m <= 40:
        return None
    return m, s or None, lo, hi


class Articulo:
    def __init__(self, d, propio, lista):
        e = d["extraccion"]
        self.pmcid, self.e, self.propio, self.sup = d["pmcid"], e, propio, set()
        self.G = {g["id"]: dict(n=R.entero(g["n"]), d=g["descripcion"], p=g["parte_de"] if g["parte_de"] in {x["id"] for x in e["grupos"]} else "total") for g in e["grupos"]}
        self.G.setdefault("total", dict(n=None, d="", p=""))
        self.n = self.G["total"]["n"] or propio["n"] or max([g["n"] or 0 for g in self.G.values()])
        self.G["total"].update(n=self.n, p="")
        una = [x for x in e["histologias"] if sarcoma(x)]
        self.histologia = una[0] if len(una) == 1 and len(e["histologias"]) == 1 else None
        self._datos(lista)
        self._particiones()

    def _datos(self, lista):
        """Bloques: una variable, con sus niveles × grupos (cuentas) o sus grupos (numérica)."""
        B, Q = c.defaultdict(lambda: c.defaultdict(dict)), c.defaultdict(dict)
        for v in self.e["datos"]:
            x = U.dato(v)
            k, f, niv = x["variable"], v["formato"], x["nivel"].strip()
            if k not in lista:
                continue
            for w in v["valores"]:
                g = self.G.get(w["grupo"])
                if not g or g["n"] == 1:
                    continue
                if f in ("n", "n_pct", "pct"):
                    if f == "n" and not niv and v["unidad"].strip() and not re.search("pac|patient|caso|case|%", v["unidad"], re.I):
                        continue
                    y = R.cuenta(w["valor"], f, g["n"])
                    if y is not None and g["n"]:
                        B[k, v["etiqueta"], v["momento"]][niv][w["grupo"]] = y / g["n"]
                elif not niv:
                    y = distribucion(k, f, v["unidad"], w["valor"])
                    if y:
                        Q[k, v["etiqueta"], v["momento"], v["unidad"]].setdefault(w["grupo"], y)
        orden = {"diagnostico": 0, "antes_tratamiento": 1}
        self.cat, self.numericas, self.unidades = {}, {}, {}
        cubre = lambda q: max((self.G[g]["n"] or 0) for w in B[q].values() for g in w) if any(B[q].values()) else 0     # noqa: E731
        for q in sorted(B, key=lambda q: (orden.get(q[2], 2), -round(5 * cubre(q) / max(1, self.n or 1)), -sum(len(w) for w in B[q].values()))):
            b, vistos = {}, {}
            for niv, w in B[q].items():
                if w and not FALTA.search(niv) and (niv or q[0] not in NUCLEO):
                    z = vistos.setdefault(norma(niv).rstrip("s"), niv)          # «≥60» y «≥ 60» son el mismo nivel
                    b.setdefault(z, {}).update({x: y for x, y in w.items() if x not in b.get(z, {})})
            if b and (q[0] not in self.cat or len(self.cat[q[0]]) < 2 <= len(b)):
                self.cat[q[0]] = b
        for q in sorted(Q, key=lambda q: (orden.get(q[2], 2), -len(Q[q]))):
            if q[0] not in self.numericas:
                self.numericas[q[0]], self.unidades[q[0]] = Q[q], "años" if q[0] in EDAD else "cm" if q[0] in TAM else q[3]
        for k in list(self.cat):
            if k in self.numericas and not any(N.intervalo(x) for x in self.cat[k]):
                del self.cat[k]

    def _particiones(self):
        """Grupos que se excluyen entre sí dentro del mismo grupo padre."""
        G, col = self.G, c.Counter()
        for v in self.e["datos"]:
            col[tuple(sorted({w["grupo"] for w in v["valores"]} & set(G)))] += 1
        for q, v in c.Counter(tuple(r["valores"]) for r in self.propio["curvas"]).items():
            col[tuple(sorted(set(q) & set(G)))] += v
        def vale(g, v=()):                                   # el padre tiene que ser un grupo utilizable; si no, cuelga del total
            return g == "total" or g not in v and bool(G[g]["n"]) and G[g]["n"] > 1 and vale(G[g]["p"], (*v, g)) and G[g]["n"] <= (G[G[g]["p"]]["n"] or 0) * 1.001
        for g, x in G.items():
            if g != "total" and not vale(x["p"]):
                x["p"] = "total"
        hijos = c.defaultdict(list)
        for g, x in G.items():
            if g != "total" and x["n"] and x["n"] > 1 and x["n"] <= (G[x["p"]]["n"] or 0) * 1.001:
                hijos[x["p"]].append(g)
        self.part, usados = [], set()                        # (padre, [grupos])
        for p, l in hijos.items():
            n = G[p]["n"]
            for q, _ in col.most_common():
                s = [g for g in q if g in l and g not in usados]
                if len(s) > 1 and sum(G[g]["n"] for g in s) <= n * 1.02:
                    self.part.append((p, s))
                    usados.update(s)
            r = [g for g in l if g not in usados]
            i = 0
            while i < len(r):                                # grupos seguidos que suman el padre
                t, j = 0, i
                while j < len(r) and t < n * .98:
                    t += G[r[j]]["n"]
                    j += 1
                k = j if j - i > 1 and n * .98 <= t <= n * 1.02 else i + 1
                self.part.append((p, r[i:k]))
                i = k
        prof = lambda g: 0 if g == "total" else 1 + prof(G[g]["p"]) if G[g]["p"] else 1     # noqa: E731
        self.part.sort(key=lambda x: prof(x[0]))
        self.define = {}                                      # grupo -> [(variable, nivel)] que lo define
        for p, s in self.part:
            for k, b in self.cat.items():
                m = {}
                for g in s:
                    f, dg = CANON.get(k), norma(G[g]["d"])
                    for niv, w in b.items():
                        a = w.get(p)
                        igual = f and f(niv) is not None and f(niv) == f(G[g]["d"]) or norma(niv) and re.search(rf"(?<!\w){re.escape(norma(niv))}(?!\w)", dg)
                        if igual and a is not None and abs(a * G[p]["n"] - G[g]["n"]) <= max(1, .03 * G[g]["n"]):
                            m.setdefault(g, niv)
                if m and len(set(m.values())) == len(m) and len(m) >= len(s) - 1:
                    for g, niv in m.items():
                        self.define.setdefault(g, []).append((k, niv))

    # ---------------------------------------------------------------- generación
    def grupos(self, m, g):
        D = {"total": np.ones(m, bool)}
        for p, s in self.part:
            i = np.flatnonzero(D[p])
            q = np.cumsum([self.G[x]["n"] for x in s]) / max(self.G[p]["n"], sum(self.G[x]["n"] for x in s))
            u = (g.permutation(len(i)) + g.random(len(i))) / max(1, len(i))
            j = np.searchsorted(q, u, side="right")
            for k, x in enumerate(s):
                D[x] = np.zeros(m, bool)
                D[x][i[j == k]] = True
        return D

    def categorica(self, k, b, D, g, m):
        niv = list(b)
        uno = len(niv) == 1
        gs = [x for x in D if any(x in w for w in b.values())]
        if not gs:
            return None
        if uno:                                              # solo se da el «sí» (o un nivel): el resto es «no» o queda vacío
            si = not niv[0] or N.si_no(niv[0]) in ("si", "no")
            niv = [niv[0] or "sí", ("no" if N.si_no(niv[0] or "sí") == "si" else "sí") if si else ""]
            T = {x: np.array([b[list(b)[0]].get(x, 0), 0]) for x in gs}
        else:
            niv = niv + [""]
            T = {x: np.array([b[y].get(x, 0) for y in niv[:-1]] + [0.0]) for x in gs}
        multi = not uno and k not in NUCLEO and np.mean([t.sum() > 1.05 for t in T.values()]) > .5
        for x, t in T.items():
            if t.sum() > 1 and not multi:
                t /= t.sum()
            t[-1] = max(0, 1 - t[:-1].sum())
        vale = np.zeros(m, bool)
        for x in gs:
            vale |= D[x]
        peso = np.array([self.G[x]["n"] or 1 for x in gs], float)
        base = T["total"] if "total" in T else (np.array([T[x] for x in gs]) * peso[:, None]).sum(0) / peso.sum()
        if multi:
            P = np.tile(np.clip(base[:-1], .001, .999), (m, 1))
            for _ in range(8):
                for x in gs:
                    P[D[x]] = np.clip(P[D[x]] * (T[x][:-1] / np.maximum(P[D[x]].mean(0), 1e-9)), 0, 1) if D[x].any() else 0
            S = g.random(P.shape) < P
            o = np.array(["; ".join(y for y, z in zip(niv, s) if z) for s in S], object)
        else:
            P = np.tile(np.maximum(base, 1e-6), (m, 1))
            for x, l in self.define.items():                 # el grupo «hombres» son hombres
                for v, y in l:
                    if v == k and y in niv and x in D:
                        P[D[x]] = np.where(np.arange(len(niv)) == niv.index(y), 1, 1e-9)
            fijo = np.zeros(m, bool)
            for x, l in self.define.items():
                if any(v == k for v, _ in l) and x in D:
                    fijo |= D[x]
            P /= P.sum(1, keepdims=True)
            for _ in range(25):
                for x in gs:
                    i = D[x] & ~fijo
                    if i.any():
                        q = np.maximum(T[x] * D[x].sum() - P[D[x] & fijo].sum(0), 0)
                        P[i] *= q / np.maximum(P[i].sum(0), 1e-12)
                        P[i] = np.maximum(P[i], 1e-12)
                        P[i] /= P[i].sum(1, keepdims=True)
            u = g.random((m, 1))
            o = np.array(niv, object)[np.minimum((P.cumsum(1) < u).sum(1), len(niv) - 1)]
        o[~vale] = ""
        return o

    def numerica(self, k, w, D, g, m):
        gs = [x for x in D if x in w]
        if not gs:
            return None
        s = [y[1] / abs(y[0]) for y in w.values() if y[1] and y[0]]
        if not s:
            self.sup.add(f"dispersion:{k}")                  # solo da la media o la mediana
        cv = float(np.median(s)) if s else .35
        log = min(y[0] for y in w.values()) > 0 and all(y[2] is None or y[2] > 0 for y in w.values()) and (cv > .5 or np.mean([y[3] - y[0] > 1.8 * (y[0] - y[2]) for y in w.values() if y[3] is not None] or [0]) > .5)
        f = math.log if log else float
        L, S = {}, {}
        for x in gs:
            c0, d, lo, hi = w[x]
            d = d or cv * abs(c0) or 1
            L[x] = f(c0)
            S[x] = ((math.log(hi) - math.log(lo)) / 4.5 if lo and hi and hi > lo else math.sqrt(math.log(1 + (d / c0) ** 2))) if log else d
        loc, esc, lo, hi = np.full(m, np.nan), np.ones(m), np.full(m, -np.inf), np.full(m, np.inf)
        for x in sorted(gs, key=lambda x: x != "total"):
            i = D[x]
            loc[i & np.isnan(loc)] = L[x]
            esc[i] = S[x]
            if w[x][2] is not None:
                lo[i], hi[i] = np.maximum(lo[i], w[x][2]), np.minimum(hi[i], w[x][3])
        for _ in range(12):
            for x in gs:
                if D[x].any():
                    loc[D[x]] += L[x] - np.nanmean(loc[D[x]])
        z = np.clip(g.standard_normal(m), -2.6, 2.6)
        o = loc + esc * z
        o = np.exp(o) if log else o
        if k in EDAD:
            lo, hi = np.maximum(lo, 0), np.minimum(hi, 100)
        elif all(y[0] >= 0 and (y[2] is None or y[2] >= 0) for y in w.values()):
            lo = np.maximum(lo, 0)
        malo = (hi < lo)
        lo[malo], hi[malo] = -np.inf, np.inf
        fuera = (o < lo) | (o > hi)                          # fuera del rango publicado: se vuelve a sortear dentro
        for _ in range(6):
            q = loc[fuera] + esc[fuera] * g.standard_normal(fuera.sum())
            o[fuera] = np.exp(np.clip(q, -30, 30)) if log else q
            fuera = (o < lo) | (o > hi)
        return np.clip(o, lo, hi)

    def generar(self, m, g):
        """-> (columnas {variable: array}, pertenencia {grupo: máscara})."""
        D = self.grupos(m, g)
        col = {}
        for k, b in self.cat.items():
            o = self.categorica(k, b, D, g, m)
            if o is not None:
                col[k] = o
        num = {}
        for k, w in self.numericas.items():
            o = self.numerica(k, w, D, g, m)
            if o is not None:
                num[k] = o
        self._correlaciones(num, D, g)
        for x, cats in ((EDAD, ("grupo_edad",) + EDAD), (TAM, TAM)):       # la edad cae dentro de su tramo
            for k in x:
                for q in cats:
                    if k in num and q in col:
                        self._en_tramo(num[k], col[q], g)
                        break
        for k, o in num.items():
            if k in col:
                col[k + "_grupo"] = col[k]
            col[k] = o
        if self.histologia:
            h = col.setdefault("histologia_definitiva", np.full(m, "", object))
            if not any(h != ""):
                h[:] = self.histologia
        for p, s in self.part:                               # si el grupo dice el sexo o la histología, el paciente los lleva
            for x in s:
                for k, f in (("sexo", N.sexo), ("histologia_definitiva", N.histologia)):
                    v = f(self.G[x]["d"]) if len(self.G[x]["d"]) < 60 else None
                    if v:
                        h = col.setdefault(k, np.full(m, "", object))
                        h[D[x] & (h == "")] = v
        col.update(self.supervivencia(col, D, g, m))
        return col, D

    def _correlaciones(self, num, D, g):
        hecho = set()
        for r in sorted(self.propio["correlaciones"], key=lambda r: -abs(r["coef"])):
            a, b = r["a"], r["b"]
            if a not in num or b not in num or b in hecho:
                a, b = b, a
            if a not in num or b not in num or b in hecho or r["grupo"] not in D:
                continue
            for i in self._celdas(D, r["grupo"]):
                y = num[b][i]
                if len(y) > 2:
                    o = np.argsort(np.argsort(num[a][i])) / len(y) - .5
                    z = r["coef"] * o * math.sqrt(12) + math.sqrt(1 - r["coef"] ** 2) * g.standard_normal(len(y))
                    num[b][i] = np.sort(y)[np.argsort(np.argsort(z))]
            hecho.update((a, b))

    def _celdas(self, D, x):
        s = next((s for p, s in self.part if p == x), [])
        r = D[x].copy()
        for y in s:
            r &= ~D[y]
        return [np.flatnonzero(D[y]) for y in s if D[y].any()] + ([np.flatnonzero(r)] if r.any() else [])

    @staticmethod
    def _en_tramo(x, t, g):
        I = {v: N.intervalo(v) for v in set(t) if v}
        I = {v: i for v, i in I.items() if i}
        if len(I) < 2:
            return
        d = np.array([I[v][0] if v in I else np.nan for v in t])
        i = np.flatnonzero(~np.isnan(d) & ~np.isnan(x))
        o = i[np.lexsort((g.random(len(i)), d[i]))]
        x[o] = np.sort(x[i])
        s = np.sort(x[i])
        for v, (lo, hi) in I.items():
            j = i[t[i] == v]
            lo, hi = max(lo, s[0] if s[0] < hi else lo), min(hi, max(s[-1], lo + 1))
            if not np.isfinite(lo) or not np.isfinite(hi):
                continue
            f = j[(x[j] < lo) | (x[j] > hi)]
            x[f] = lo + (hi - lo) * g.random(len(f))

    # ---------------------------------------------------------------- supervivencia global
    def objetivos(self):
        """{grupo: {mes: probabilidad de seguir vivo}}, con lo que publica para la supervivencia global."""
        T, ori, ev, seg = c.defaultdict(dict), c.Counter(), {}, {}
        for x in self.e["supervivencia"]:
            g = x["grupo"]
            v = nums(x["valor"])
            if g not in self.G or not v or re.search(r"not reached|no alcanzad|\bNR\b", x["valor"], re.I):
                continue
            mes = lambda t, u: t * 12 if re.search(r"a[ñn]o|year|yr", u, re.I) else t / 30.4 if re.search(r"d[ií]a|day", u, re.I) else t / 4.35 if re.search("sem|week", u, re.I) else t      # noqa: E731
            u = x["unidad"] + (" " + x["valor"] if not x["unidad"].strip() else "")
            if x["desenlace"] == "seguimiento" and x["formato"] in ("mediana", "media", "otro") and u.strip():
                if x["formato"] == "mediana" or g not in seg:
                    seg[g] = mes(v[0], u)
            if x["desenlace"] != "os":
                continue
            if x["formato"] == "mediana" and not re.match(r"\s*[<>≥≤]", x["valor"]) and 0 < mes(v[0], u) < 600:
                T[g][round(mes(v[0], u), 2)] = .5
                ori[x["origen_tiempo"]] += 1
            elif x["formato"] == "probabilidad" and nums(x["tiempo"]):
                t = mes(nums(x["tiempo"])[0], u)
                p = v[-1] if re.search(r"\(\s*[\d.]+\s*%\s*\)", x["valor"]) else v[0]
                p = p / 100 if p > 1 or "%" in x["valor"] else p
                if 0 <= p <= 1 and 0 < t < 600:
                    T[g][round(t, 2)] = min(.995, max(.005, p))
                    ori[x["origen_tiempo"]] += 1
            elif x["formato"] == "n_eventos" and not x["tiempo"].strip() and self.G[g]["n"] and v[0] <= self.G[g]["n"] and v[0] == int(v[0]):
                ev[g] = v[0] / self.G[g]["n"]
                ori[x["origen_tiempo"]] += .1
        self.seguimiento = seg
        if not T:
            for g, p in ev.items():                          # solo muertes: con el seguimiento mediano sale una tasa aproximada
                s = seg.get(g) or seg.get("total")
                if s and s > 0:
                    T[g][round(s, 2)] = min(.995, max(.005, 1 - p))
                    self.sup.add("curva desde muertes y seguimiento")
        for g, t in T.items():                               # una supervivencia no puede subir
            for a in sorted(t):
                if any(b < a and t[b] < t[a] - .02 for b in t):
                    self.sup.add("curva incoherente en el artículo")
        return T, (ori.most_common(1) or [("no_consta", 0)])[0][0]

    def terminos(self, col, D, m, desenlace="os"):
        """Suma de log HR propios de cada paciente. Con ajustados se usan solo esos: juntos vienen del mismo modelo."""
        l = [r for r in self.propio["supervivencia"] if r["usar"] and r["medida"] == "hr" and dict(M.DES)[desenlace].search(r["desenlace"].strip()) and r["variable"] in col and r["grupo"] in D]
        a = [r for r in l if r["ajustado"] == "ajustado"]
        self.n_hr, eta, hecho = 0, np.zeros(m), c.defaultdict(set)
        for r in a or l:
            k, y = r["variable"], col[r["variable"]]
            x, ref = r["categoria"].strip(), r["referencia"].strip()
            cl = (r["grupo"], norma(x))
            if cl in hecho[k] or hecho[k] and next(iter(hecho[k]))[0] != r["grupo"]:
                continue
            if y.dtype != object:
                e = self._numerico(k, y, x, ref, math.exp(r["log"]))
            else:
                i, j = self._es(k, y, x), self._es(k, y, ref) if ref else None
                if j is None or not j.any():
                    j = ~i & (y != "") if not ref else np.zeros(m, bool)
                if not i.any() and not j.any() or (i & j).any() or ref and not j.any():
                    continue
                e = i * 1.0
            if e is None:
                continue
            hecho[k].add(cl)
            eta += np.where(D[r["grupo"]], np.nan_to_num(e) * r["log"], 0)
            self.n_hr += 1
        return np.clip(eta, -5, 5)

    @staticmethod
    def _es(k, y, t):
        f = CANON.get(k)
        c0, q = f(t) if f else N.si_no(t), norma(t)
        f = f or N.si_no
        o = {}
        for v in set(y):
            o[v] = bool(v) and (norma(v) == q or c0 is not None and f(v) == c0)
            if v and not o[v]:
                a, b = N.intervalo(v), N.intervalo(t)
                o[v] = bool(a and b and a[0] >= b[0] - .01 and a[1] <= b[1] + .01)
        return np.array([o[v] for v in y])

    @staticmethod
    def _numerico(k, y, x, ref, hr):
        i, j = N.intervalo(x) if x else None, N.intervalo(ref) if ref else None
        if i:
            return ((y >= i[0]) & (y <= i[1])) * 1.0
        if not x and not ref or re.search(r"\b(?:per|por|each|cada|increase|continu)", x, re.I):
            paso = 10 if re.search(r"\b10\b|decade", x) else 5 if re.search(r"\b5\b", x) else 1
            s = np.nanstd(y)
            if s > 0 and abs(math.log(hr)) * s / paso < 2.5:           # si no, la cifra no puede ser por unidad
                return (y - np.nanmean(y)) / paso
        return None

    def supervivencia(self, col, D, g, m):
        T, origen = self.objetivos()
        T = {x: t for x, t in T.items() if x in D and D[x].any()}
        self.con_os = bool(T)
        if not T:
            return {}
        eta = self.terminos(col, D, m)
        ks = []
        for t in T.values():
            q = sorted((a, p) for a, p in t.items() if .01 < p < .99)
            if len(q) > 1 and q[-1][0] > q[0][0] * 1.2:
                b = np.polyfit(np.log([a for a, _ in q]), np.log(-np.log([p for _, p in q])), 1)[0]
                ks.append(min(2.0, max(.4, b)))
        if not ks:
            self.sup.add("forma de la curva")
        k = float(np.median(ks)) if ks else 1.0
        vale = np.zeros(m, bool)
        for x in T:
            vale |= D[x]
        # curva base de cada paciente: la del grupo suyo con más puntos publicados, que pasa por todos ellos
        curva, cual = [], np.full(m, -1)
        for x in sorted(T, key=lambda x: (len(T[x]), x != "total")):
            q = sorted((math.log(a), math.log(-math.log(p))) for a, p in T[x].items())
            y = np.maximum.accumulate([b for _, b in q]) + 1e-3 * np.arange(len(q))
            lt = np.array([a for a, _ in q])
            lt, y = np.r_[lt[0] - 9, lt, lt[-1] + 9], np.r_[y[0] - 9 * k, y, y[-1] + 9 * k]     # fuera de lo publicado sigue la misma forma
            cual[D[x]] = len(curva)
            curva.append((lt, y))

        def lnH(t):
            o = np.zeros(m)
            for j, (lt, y) in enumerate(curva):
                o[cual == j] = np.interp(math.log(t), lt, y)
            return o
        h = eta + 0.0
        ref = {x: min(t.items(), key=lambda a: abs(a[1] - .5)) for x, t in T.items()}     # se ancla en el punto más informativo
        base = {x: lnH(t) for x, (t, _) in ref.items()}
        for _ in range(15):
            for x, (_, p) in ref.items():
                i = D[x]
                a, b = -6.0, 6.0
                H = np.exp(np.clip(h[i] + base[x][i], -40, 40))
                if abs(np.exp(-H).mean() - p) < .002:
                    continue
                for _ in range(22):
                    c0 = (a + b) / 2
                    a, b = (c0, b) if np.exp(-H * math.exp(c0)).mean() > p else (a, c0)
                h[i] += (a + b) / 2
        u, t = np.log(np.maximum(g.exponential(size=m), 1e-12)) - h, np.full(m, 600.0)
        for j, (lt, y) in enumerate(curva):
            i = cual == j
            t[i] = np.exp(np.minimum(np.interp(u[i], y, lt), 9))
        s = self.seguimiento.get("total") or (np.median(list(self.seguimiento.values())) if self.seguimiento else None)
        if not s or s <= 0:
            s = max(max(q) for q in T.values())
            self.sup.add("seguimiento")
        cen = np.maximum(.1, s * g.gamma(4, 1 / 3.67, m))
        o = np.minimum(np.minimum(t, cen), 600)
        return dict(os_meses=np.where(vale, o, np.nan), os_evento=np.where(vale, (t <= cen).astype(float), np.nan), os_origen=np.where(vale, origen, "").astype(object))


FIJO = re.compile(r"dosis|ciclos|fraccion|lineas|numero|puntuacion|score|escala|grado|estadio|ecog|karnofsky|(?:^|_)ano(?:_|$)|indice_charlson|lesiones|intensidad|copias|exon")
ESTABLE = re.compile(r"^(?:talla|sodio|cloro|cloruro|calcio|potasio|ph(?:_|$)|temperatura|saturacion|magnesio|albumina|proteinas)")     # el cuerpo los mantiene en un margen estrecho
MESES = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|(?-i:May)|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b\.?"
MEDIDA = re.compile(r"\d+(?:[.,]\d+)?(?=(?:\s*(?:cm|mm))?(?:\s*[x×*]\s*\d+(?:[.,]\d+)?(?:\s*(?:cm|mm))?)*\s*(?:cm|mm)\b(?!\s*[23³²/]))", re.I)


def sin_fecha(t):
    """«12 March 2021» -> «2021»; «March 5» desaparece."""
    t = re.sub(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:de\s+)?{MESES}\s*,?\s*(?:de\s+)?(?=(?:19|20)\d\d\b)|\b{MESES}\s*(?:\d{{1,2}}(?:st|nd|rd|th)?\b)?\s*,?\s*(?:de\s+|of\s+)?(?=(?:19|20)\d\d\b)", "", t, flags=re.I)
    t = re.sub(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:de\s+)?{MESES}|\b{MESES}\s*\d{{1,2}}(?:st|nd|rd|th)?\b", "", t, flags=re.I)
    return re.sub(r"\b((?:19|20)\d\d)[-/.]\d{1,2}(?:[-/.]\d{1,2})?\b|\b\d{1,2}[-/.](?:\d{1,2}[-/.])?((?:19|20)\d\d)\b", lambda m: m.group(1) or m.group(2), t)


def variante(f, g):
    """Mueve juntas las cifras que van juntas: todas las edades lo mismo y todos los tamaños, también los del texto, en la misma proporción."""
    o = dict(f)
    edad = f.get("edad_diagnostico", f.get("edad_otro_momento"))
    edad = edad if isinstance(edad, float) else None
    z = lambda s: math.exp(s * float(np.clip(g.standard_normal(), -2, 2)))     # noqa: E731
    d, k, t = g.normal(0, min(2.5, .06 * edad)) if edad else 0, z(.08), z(.1)
    if edad:                                                 # un niño sigue siendo niño y un adulto, adulto
        lo, hi = (0, 17.9) if edad < 18 else (18, 102)
        d = min(max(edad + d, min(lo, edad)), max(hi, edad)) - edad
    for v, x in f.items():
        if isinstance(x, str) and v not in ("grupos_articulo", "margenes", "estadio_t"):
            o[v] = MEDIDA.sub(lambda m: f"{float(m.group().replace(',', '.')) * k:.2g}", x)
        if not isinstance(x, float) or v == "os_evento" or FIJO.search(v):
            continue
        if v in EDAD:
            o[v] = max(0.0, x + d)
        elif v.startswith("tamano") or v.endswith("_cm") and not v.startswith("talla"):
            o[v] = x * k
        elif v.startswith("volumen_tumor"):
            o[v] = x * k ** 3
        elif re.search(r"tiempo|duracion|supervivencia|os_meses|seguimiento|intervalo|latencia", v):
            o[v] = x * t
        else:
            y = x * z(.01 if ESTABLE.search(v) else .05)
            o[v] = min(y, 100.0) if v.endswith("_pct") and x <= 100 else y
    return o


def pacientes(a, m, g):
    """Artículo que describe a sus pacientes uno a uno: se remuestrean pacientes enteros, con sus relaciones reales."""
    ids = [x for x in a.propio["pacientes"] if sarcoma(a.G[x]["d"])]
    sup = c.defaultdict(dict)
    for x in a.e["supervivencia"]:
        v = nums(x["valor"])
        if v and x["desenlace"] in ("os", "seguimiento") and x["unidad"].strip() and v[0] >= 0:
            u = x["unidad"]
            sup[x["grupo"]][x["desenlace"]] = (v[0] * 12 if re.search(r"a[ñn]o|year|yr", u, re.I) else v[0] / 30.4 if re.search(r"d[ií]a|day", u, re.I) else v[0] / 4.35 if re.search("sem|week", u, re.I) else v[0]), x["origen_tiempo"]
    F = {}
    for x in ids:
        f = {}
        for k, niv, val, u, mom in a.propio["pacientes"][x]:
            y = nums(val)
            if k in EDAD + TAM or y and re.fullmatch(r"\s*[-−]?[\d.,·]+\s*", val) and not niv:
                y = [R.meses_a_anos(z, u) if k in EDAD else R.a_cm(z, u) if k in TAM else z for z in y]
                y = [z for z in y if z is not None]
                if y and k not in f and not (k in EDAD and y[0] > 105 or k in TAM and max(y) > 60):
                    f[k] = max(y) if k in TAM else y[0]
            elif not FALTA.search(val) and val.strip() not in ("-", "–", "—", "0"):
                if k.startswith("centro"):
                    continue
                f[k] = sin_fecha(niv) if niv and re.fullmatch(r"(?:1|\+|x|yes|1 ?\(100 ?%?\))", val.strip(), re.I) else sin_fecha(val)
        if "histologia_definitiva" not in f and a.histologia:
            f["histologia_definitiva"] = a.histologia
        if not sarcoma(str(f.get("histologia_definitiva", ""))):
            continue
        ev = f.get("estado_vital")
        ev = None if not isinstance(ev, str) else 1.0 if re.search(r"dead|died|death|\bdo[dcu]\b|deceased|muert|fallec|exitus|\bddd\b", ev, re.I) else 0.0 if re.search(r"alive|vivo|\bned\b|\bawd\b|living|surviv", ev, re.I) else None
        t = sup[x].get("os") or sup[x].get("seguimiento")
        if ev is not None and t:
            f["os_meses"], f["os_evento"], f["os_origen"] = t[0], ev, t[1]
        F[x] = f
    ids = list(F)
    if len(ids) < 5:
        return None
    o = np.concatenate([g.permutation(len(ids)) for _ in range(-(-m // len(ids)))])[:m]
    filas = []
    for i in o:
        f = dict(variante(F[ids[i]], g), paciente_origen=f"{a.pmcid}-{ids[i]}")
        filas.append(f)
    return filas
