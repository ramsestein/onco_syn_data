# -*- coding: utf-8 -*-
"""Lanzador del corpus contra un servidor falso: no gasta nada."""
import importlib.util, json, os, sys, tempfile, threading, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import deepseek as DS                                      # noqa: E402
from presupuesto import Parada, Presupuesto                # noqa: E402
s = importlib.util.spec_from_file_location("corpus", os.path.join(RAIZ, "scripts", "10_corpus.py"))
C = importlib.util.module_from_spec(s); s.loader.exec_module(C)
os.environ["DEEPSEEK_API_KEY"] = "falsa"
DS.ESPERAS = (0.01,) * 3
MODO, VISTAS, COBRADO = ["bien"], [], [0.0]
ESQ = {"type": "object", "properties": {"a": {"type": "string"}}}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        VISTAS.append(1)
        m = MODO[0] if isinstance(MODO[0], str) else MODO[0].pop(0)
        if m.isdigit():
            self.send_response(int(m)); self.end_headers(); return
        if m == "corte":
            self.send_response(200); self.send_header("Content-Length", "999"); self.end_headers(); self.wfile.write(b"{"); self.connection.close(); return
        time.sleep(0.01)
        COBRADO[0] += 1000 * .15e-6 + 5000 * .6e-6
        b = json.dumps({"model": "x", "usage": {"prompt_tokens": 1000, "completion_tokens": 5000},
                        "choices": [{"finish_reason": "stop", "message": {"content": '{"a":"1"}'}}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
DS.URL = f"http://127.0.0.1:{srv.server_port}/"
D = tempfile.mkdtemp()
NOCHE = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)     # sábado: siempre barato
pedir = lambda: DS.pedir("s" * 300, "u" * 300, ESQ, "low", 10000)


def nuevo(nombre, tope, **k):
    DS.PRESUPUESTO = P = Presupuesto(os.path.join(D, nombre), tope, **{"ahora": lambda: NOCHE, **k}); VISTAS.clear(); COBRADO[0] = 0
    return P


def art(r):
    return {"extraccion": pedir()[3]}


# 1 tope: con 40 hilos no se pasa nunca, y un segundo lanzamiento no puede gastar más
MODO[0] = "bien"; P = nuevo("a", 0.10)
C.correr([{"pmcid": str(i)} for i in range(200)], D, P, 40, lambda s: None, art)
assert "tope" in P.motivo and COBRADO[0] <= 0.10 and abs(P.gastado - COBRADO[0]) < 1e-9 and P.reservado < 1e-9, (COBRADO, P.gastado)
assert COBRADO[0] > 0.085, COBRADO
g = P.gastado; P = nuevo("a", 0.10); assert abs(P.gastado - g) < 1e-4
C.correr([{"pmcid": str(i)} for i in range(50)], D, P, 40, lambda s: None, art); assert P.gastado <= 0.10
# 2 horario: espera durante la hora punta y su margen, y no envía hasta que acaba
T = [datetime(2026, 12, 23, 5, 55, tzinfo=timezone.utc)]
def duerme(s): assert not VISTAS; T[0] += timedelta(minutes=5)
P = nuevo("b", 1, ahora=lambda: T[0], dormir=duerme); pedir(); assert T[0].hour == 10 and T[0].minute == 0, T
for h, m, b in ((0, 49, 1), (0, 51, 0), (3, 59, 0), (4, 0, 1), (5, 51, 0), (9, 59, 0), (10, 0, 1)):
    T[0] = datetime(2026, 12, 23, h, m, tzinfo=timezone.utc); assert P.barato() == bool(b), (h, m)
T[0] = datetime(2026, 12, 23, 6, 1, tzinfo=timezone.utc); g = P.gastado
P.reservado += 1; P.despues(1, {"prompt_tokens": 0, "completion_tokens": 1000}); assert abs(P.gastado - g - .0012) < 1e-9   # acabó en punta: doble
# 3 saturación: reintenta sin apuntar gasto; corte a medias: apunta el máximo
P = nuevo("c", 1); MODO[0] = ["429", "503", "bien"]; assert pedir()[3] and abs(P.gastado - COBRADO[0]) < 1e-9
P = nuevo("d", 1); MODO[0] = ["corte", "bien"]; assert pedir()[3] and P.gastado > COBRADO[0] + .005 and P.reservado < 1e-9
# 4 cuenta sin saldo: para todo
P = nuevo("e", 1); MODO[0] = "402"; C.correr([{"pmcid": str(i)} for i in range(300)], D, P, 10, lambda s: None, art)
assert "402" in P.motivo and len(VISTAS) <= 10 and P.gastado == 0, (P.motivo, len(VISTAS))
# 5 fallos en cadena: para; pocos fallos: sigue y los devuelve
P = nuevo("f", 9); MODO[0] = "400"; C.correr([{"pmcid": str(i)} for i in range(300)], D, P, 10, lambda s: None, art)
assert "mitad" in P.motivo and len(VISTAS) < 90
P = nuevo("g", 9); MODO[0] = "bien"
def aveces(r):
    if int(r["pmcid"]) % 10 == 0: raise ValueError("x")
    return art(r)
assert len(C.correr([{"pmcid": str(i)} for i in range(100)], D, P, 10, lambda s: None, aveces)) == 10 and not P.motivo
# 6 parada pedida
P = nuevo("h", 9); P.parar("prueba")
try: pedir(); raise SystemExit("no ha parado")
except Parada: assert not VISTAS
# 7 lista: elegibles, sin repetir, estudios primero; candado reconoce procesos vivos
if os.path.exists(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv")):     # solo con el corpus descargado
    L = C.lista(); assert len(L) == len({r["pmcid"] for r in L}) == 13471
    dis = [r["diseno"] for r in L]; assert dis == sorted(dis, key=lambda x: x != "estudios") and set(dis) == {"estudios", "casos"}
assert C.vivo(os.getpid()) and not C.vivo(0)
print("OK")
