# -*- coding: utf-8 -*-
"""Extrae todos los artículos elegibles con DeepSeek: varios a la vez, solo en tarifa barata y con tope de gasto.

Sin --ejecutar solo dice lo que haría. Se puede cortar y volver a lanzar: sigue donde iba y el tope cuenta lo ya gastado.
Orden: primero los estudios (95 % del dataset) y luego los casos, al azar dentro de cada grupo.
Para detenerlo con cuidado: crear el fichero salida/corpus/PARAR.
Avance: salida/corpus/estado.json y registro.txt.
"""
import argparse, collections, csv, importlib.util, json, os, random, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import deepseek as DS                                      # noqa: E402
import formato as F                                        # noqa: E402
from presupuesto import Parada, Presupuesto                # noqa: E402
_s = importlib.util.spec_from_file_location("extraer", os.path.join(RAIZ, "scripts", "05_extraer.py"))
X = importlib.util.module_from_spec(_s)
_s.loader.exec_module(X)
MODELO = "deepseek-flash-low"


def saldo():
    q = urllib.request.Request("https://api.deepseek.com/user/balance",
                               headers={"Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]})
    with urllib.request.urlopen(q, timeout=30) as r:
        return sum(float(b["total_balance"]) for b in json.loads(r.read())["balance_infos"] if b["currency"] == "USD")


def lista():
    with open(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv"), encoding="utf-8") as f:
        R = [r for r in csv.DictReader(f) if r["estado"] in ("elegible_comercial", "elegible_no_comercial")]
    random.Random(2026).shuffle(R)
    return sorted(R, key=lambda r: r["diseno"] != "estudios")


def correr(filas, dst, P, hilos, di, extraer):
    """Una pasada. Devuelve los artículos que han fallado."""
    fallos, ult, n, cerrojo = [], collections.deque(maxlen=60), collections.Counter(), threading.Lock()

    def tarea(r):
        if P.motivo:
            return
        try:
            ok = bool(extraer(r)["extraccion"])
            det = "sin respuesta válida"
        except Parada:
            return
        except Exception as e:                             # un artículo no puede tumbar a los demás
            ok, det = False, f"{type(e).__name__}: {str(e)[:150]}"
        with cerrojo:
            n["ok" if ok else "fallo"] += 1
            ult.append(ok)
            if not ok:
                fallos.append(r)
                di(f"  fallo {r['pmcid']}: {det}")
            if len(ult) == 60 and sum(ult) < 30:
                P.parar("más de la mitad de los últimos 60 artículos ha fallado")
    with ThreadPoolExecutor(hilos) as ex:
        list(ex.map(tarea, filas))
    di(f"pasada terminada: {n['ok']} bien, {n['fallo']} con fallo" + (f" | parado: {P.motivo}" if P.motivo else ""))
    return fallos


def vivo(pid):
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    c = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(c))
    k.CloseHandle(h)
    return c.value == 259


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tope", type=float, required=True, help="dólares como máximo, contando lanzamientos anteriores")
    ap.add_argument("--hilos", type=int, default=60)
    ap.add_argument("--max", type=int, help="solo los primeros N pendientes")
    ap.add_argument("--clave-de")
    ap.add_argument("--ejecutar", action="store_true")
    a = ap.parse_args()
    dst = os.path.join(RAIZ, "salida", "extraccion", F.VERSION, MODELO)
    tra = os.path.join(RAIZ, "salida", "corpus")
    os.makedirs(dst, exist_ok=True)
    os.makedirs(tra, exist_ok=True)
    hecho = lambda r: os.path.exists(os.path.join(dst, r["pmcid"] + ".json"))
    todos = lista()
    pend = [r for r in todos if not hecho(r)][:a.max]
    P = Presupuesto(os.path.join(tra, "gasto.jsonl"), a.tope)
    print(f"{len(todos)} elegibles, {len(pend)} por hacer {dict(collections.Counter(r['diseno'] for r in pend))} | "
          f"gastado {P.gastado:.2f} $ de {a.tope:.2f} $ | {a.hilos} a la vez | tarifa barata ahora: {P.barato()}", flush=True)
    if not a.ejecutar:
        return print("No se ha enviado nada.")
    candado, parar = os.path.join(tra, "en_marcha.pid"), os.path.join(tra, "PARAR")
    if os.path.exists(candado):
        with open(candado) as f:
            if vivo(int(f.read() or 0)):
                sys.exit("Ya hay un lanzamiento en marcha.")
    if os.path.exists(parar):
        sys.exit("Existe salida/corpus/PARAR: bórralo para continuar.")
    with open(candado, "w") as f:
        f.write(str(os.getpid()))
    X.cargar_clave(a.clave_de, "deepseek")
    DS.PRESUPUESTO = P
    reg, cer = open(os.path.join(tra, "registro.txt"), "a", encoding="utf-8", buffering=1), threading.Lock()

    def di(s):
        with cer:
            print(f"{datetime.now(timezone.utc):%m-%d %H:%M} {s}", file=reg)
    inicial = os.path.join(tra, "saldo_inicial.json")
    if not os.path.exists(inicial):
        with open(inicial, "w") as f:
            json.dump({"usd": saldo(), "gastado": P.gastado}, f)
    with open(inicial) as f:
        s0 = json.load(f)
    fin = threading.Event()

    def vigilar():
        k = 0
        while not fin.wait(15):
            k += 1
            if os.path.exists(parar):
                P.parar("parada pedida con el fichero PARAR")
            if k % 20 == 1:                                # cada 5 minutos
                try:
                    s = saldo()
                    real = s0["usd"] - s
                    if real > a.tope:
                        P.parar(f"el saldo de la cuenta ha bajado {real:.2f} $, más que el tope")
                except Exception:                          # sin saldo que mirar, sigue mandando la cuenta propia
                    real = None
                h = sum(map(hecho, todos))
                e = {"hora_utc": f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M}", "hechos": h, "total": len(todos),
                     "gastado_usd": round(P.gastado, 2), "bajada_saldo_usd": real and round(real, 2), "tope_usd": a.tope,
                     "en_pausa_por_tarifa": not P.barato(), "parado": P.motivo}
                with open(os.path.join(tra, "estado.json"), "w", encoding="utf-8") as f:
                    json.dump(e, f, ensure_ascii=False, indent=1)
                di(json.dumps(e, ensure_ascii=False))
    v = threading.Thread(target=vigilar, daemon=True)
    v.start()
    extraer = lambda r: X.llamar(None, r, X.peticion(r, MODELO, "low"), dst)
    try:
        mal = correr(pend, dst, P, a.hilos, di, extraer)
        if mal and not P.motivo:
            di(f"segunda y última vuelta para {len(mal)}")
            mal = correr(mal, dst, P, a.hilos, di, extraer)
    finally:
        fin.set()
        v.join()
        os.remove(candado)
    print(f"FIN: {sum(map(hecho, todos))} de {len(todos)} hechos, {len(mal)} con fallo, gastado {P.gastado:.2f} $"
          + (f", parado: {P.motivo}" if P.motivo else ""), flush=True)


if __name__ == "__main__":
    main()
