# -*- coding: utf-8 -*-
"""Traduce al inglés los fragmentos en español que hay dentro de las celdas del dataset (DeepSeek, tope propio de gasto).

Solo toca la versión que se entrega: el dataset interno no cambia. Se puede relanzar: sigue donde iba y busca lo que falte.
Los números se sustituyen por # para no enviar mil variantes de la misma frase y se reponen al aplicar la traducción.
Salida: salida/traduccion/fragmentos.jsonl
"""
import argparse, collections as c, csv, gzip, importlib.util, json, os, pickle, re, sys, threading
from concurrent.futures import ThreadPoolExecutor
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import deepseek as DS                                      # noqa: E402
from presupuesto import Parada, Presupuesto                # noqa: E402
DIR = os.path.join(RAIZ, "salida", "traduccion")
FIC = os.path.join(DIR, "fragmentos.jsonl")
CORTE, NUM, PAL = re.compile(r"( \| |; |: |\n)"), re.compile(r"\d+(?:[.,]\d+)*"), re.compile(r"[a-záéíóúñü]+")
# columnas con categorías propias: se traducen con la tabla fija de src/ingles.py
FIJAS = {"id", "pmcid", "paciente_origen", "record_type", "licencia", "registro", "grupo_tumoral", "relaciones_propias", "supuestos", "histologia_relacionada", "sexo_norm", "histologia_norm", "localizacion_norm", "os_origen"}
SIEMPRE = {"pais", "pais_origen", "pais_nacimiento", "raza"}
CLARAS = set("sí con sin del los las por para una desde más muerte grado hombres mujeres hombre mujer vivo vivos muerto total_ edad sexo todos otros otro otra ninguno ninguna alto alta bajo baja tumores pacientes recaída cirugía dosis tratamiento grupo cohorte serie completa parcial estable progresión".split())
SISTEMA = """You translate short clinical text fragments about sarcoma from Spanish into English for a research dataset.
Each fragment is a cell value or a patient-group name taken from a published article. The column it belongs to is given only as context.
Rules:
- Give the standard medical English a native oncologist would write, as short as the original. No comments, no additions, do not complete truncated text.
- If a fragment is already in English, or is only a code, acronym, drug, gene or proper name that is the same in English, return exactly "=".
- If it mixes both languages, translate the Spanish part and keep the rest unchanged.
- Drug names, countries, cities and histologies in English (doxorrubicina -> doxorubicin, Alemania -> Germany). Keep hospital and trial names.
- "#" stands for a number. Keep exactly the same amount of "#", in the same order.
- Keep symbols, signs (<, >, ≥, +, -) and letter case style. "sí" -> "yes", "Sí" -> "Yes". Replace underscores used as spaces by spaces when translating.
Return every fragment, with its number i and its translation en."""
ESQ = {"type": "object", "properties": {"t": {"type": "array", "items": {"type": "object", "properties": {"i": {"type": "string"}, "en": {"type": "string"}}, "required": ["i", "en"], "additionalProperties": False}}}, "required": ["t"], "additionalProperties": False}


def plantilla(s):
    return NUM.sub("#", s.strip())


def leer():
    d = {}
    if os.path.exists(FIC):
        with open(FIC, encoding="utf-8") as f:
            for l in f:
                x = json.loads(l)
                d[x["es"]] = x["en"]
    return d


def vocabulario():
    """Fragmentos distintos del dataset (y de las unidades) con la columna donde más salen."""
    csv.field_size_limit(10 ** 7)
    V, out = c.defaultdict(set), {}
    with gzip.open(os.path.join(RAIZ, "salida", "dataset", "dataset.csv.gz"), "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        h = next(r)
        ii = [i for i, k in enumerate(h) if k not in FIJAS]
        for x in r:
            for i in ii:
                if x[i]:
                    V[h[i]].add(x[i])
    for n in ("unidades.csv", "unidades_casos.csv"):
        with open(os.path.join(RAIZ, "salida", "dataset", n), encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                V["unidad"].add(r["unidad"])
    for k, vs in V.items():
        for v in vs:
            for s in CORTE.split(v)[::2]:
                q = plantilla(s)
                if re.search(r"[^\W\d_]{2}", q):
                    out.setdefault(q, k)
    return out


def espanol(hecho, T):
    """Función que dice si un fragmento parece español. Aprende de lo ya traducido: palabras que desaparecen al traducir."""
    antes, desp = c.Counter(), c.Counter()
    for a, b in hecho.items():
        x, y = set(PAL.findall(a.lower())), set(PAL.findall((a if b == "=" else b).lower()))
        antes.update(x - y)
        desp.update(y)
    aprend = {w for w, n in antes.items() if n >= 2 and n > 3 * desp[w] and len(w) > 1}
    igual = {w for w, n in desp.items() if n >= 2 and n > 3 * antes[w]}

    def f(q):
        w = PAL.findall(q.lower())
        return any(x in CLARAS or x in aprend or len(x) > 2 and T[x] < 8 and x not in igual for x in w)
    return f


def pendientes():
    with open(os.path.join(DIR, "palabras_ingles.pkl"), "rb") as f:
        T = pickle.load(f)
    H = leer()
    es = espanol(H, T)
    return [(k, q) for q, k in vocabulario().items() if q not in H and (k in SIEMPRE or es(q))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clave-de")
    ap.add_argument("--ejecutar", action="store_true")
    ap.add_argument("--limite", type=int, default=0)
    a = ap.parse_args()
    L = sorted(pendientes())
    print(len(L), "fragmentos pendientes", sum(len(q) for _, q in L), "caracteres", flush=True)
    if a.limite:
        import random
        L = sorted(random.Random(5).sample(L, a.limite))
    if not a.ejecutar:
        return
    s = importlib.util.spec_from_file_location("extraer", os.path.join(RAIZ, "scripts", "05_extraer.py"))
    X = importlib.util.module_from_spec(s)
    s.loader.exec_module(X)
    X.cargar_clave(a.clave_de, "deepseek")
    P = DS.PRESUPUESTO = Presupuesto(os.path.join(DIR, "gasto.jsonl"), 5.0)
    lotes, act = [], []
    for k, q in L:
        if act and (len(act) >= 60 or sum(len(x) for _, x in act) > 5000):
            lotes.append(act)
            act = []
        act.append((k, q))
    lotes.append(act)
    lock, n = threading.Lock(), c.Counter()

    def uno(l):
        txt, ult = [], None
        for i, (k, q) in enumerate(l):
            if k != ult:
                txt.append(f"[column: {k}]")
                ult = k
            txt.append(f"{i}\t{q}")
        try:
            _, _, _, d, inc = DS.pedir(SISTEMA, "\n".join(txt), ESQ, "low", 16000)
        except Parada as e:
            n["parada: " + str(e)] += 1
            return
        if not d:
            n["lote fallido"] += 1
            print("fallo", inc[-1][:120] if inc else "", flush=True)
            return
        with lock, open(FIC, "a", encoding="utf-8") as f:
            for x in d["t"]:
                if not x["i"].isdigit() or int(x["i"]) >= len(l) or not x["en"].strip():
                    n["descartado"] += 1
                    continue
                q, en = l[int(x["i"])][1], x["en"].strip()
                if en != "=" and en.count("#") != q.count("#"):
                    n["números no cuadran"] += 1
                    continue
                f.write(json.dumps({"es": q, "en": "=" if en == q else en}, ensure_ascii=False) + "\n")
                n["ok"] += 1
            n["lotes"] += 1
            if n["lotes"] % 100 == 0:
                print(n["lotes"], "de", len(lotes), f"{P.gastado:.2f} $", flush=True)
    with ThreadPoolExecutor(50) as ex:
        list(ex.map(uno, lotes))
    print(dict(n), f"gastado {P.gastado:.2f} $", flush=True)


if __name__ == "__main__":
    main()
