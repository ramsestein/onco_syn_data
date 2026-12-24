# -*- coding: utf-8 -*-
"""Pruebas de las relaciones con casos sencillos de resultado conocido."""
import importlib.util, math, os, sys, unittest
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))


def carga(n):
    s = importlib.util.spec_from_file_location(n, os.path.join(RAIZ, "scripts", n + ".py"))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


E, R, P = carga("13_efectos_supervivencia"), carga("14_relaciones_pares"), carga("16_relaciones_por_articulo")


class Relaciones(unittest.TestCase):
    def test_sentido(self):
        for v, a, b, r in (("sexo", "Female", "Male", ("sexo: hombre / mujer", -1)), ("margenes", "R0", "R1", ("margen: positivo / negativo", -1)), ("grado_otro", "low grade", "high grade", ("grado: alto (3) / bajo (1)", -1)),
                           ("tamano_cm", "<5 cm", "≥5 cm", ("tamano: mayor / menor", -1)), ("recibe_radioterapia", "No/Unknown", "Yes", ("radioterapia: sí / no", -1)), ("sexo", "male", "male", None), ("margenes", "Unknown", "R0", None)):
            self.assertEqual(E.contraste(v, a, b), r, (v, a, b))

    def test_efecto(self):
        y, s = E.efecto(dict(valor="2.0", ic95="1.0-4.0", p=""))
        self.assertAlmostEqual(y, math.log(2))
        self.assertAlmostEqual(s, math.log(4) / 3.92)
        self.assertIsInstance(E.efecto(dict(valor="5.0", ic95="1.0-2.0", p="")), str)

    def test_combinar(self):
        g = np.random.default_rng(1)
        s = np.full(400, .2)
        m = E.combinar(g.normal(.5, math.hypot(.3, .2), 400), s)
        self.assertAlmostEqual(m["m"], .5, delta=.06)
        self.assertAlmostEqual(m["tau"], .3, delta=.06)

    def test_registros_cuentan_una_vez(self):
        f = [dict(unidad="SEER", grupo="total", y=.5, se=.1)] * 9 + [dict(unidad="PMC1", grupo="total", y=.1, se=.1)]
        self.assertEqual(len(E.por_estudio(f)), 2)

    def test_par_dentro_de_histologia(self):
        """Dos tumores muy distintos sin relación interna: no debe aparecer relación."""
        f = [dict(histologia=h, a=int(i % 10 < p), b=int(i // 10 % 10 < p)) for h, p in (("x", 2), ("y", 8)) for i in range(400)]
        self.assertAlmostEqual(R.mh(f, "a", "b")[0], 0, delta=.01)

    def test_grupos(self):
        self.assertEqual([R.rasgo_grupo(t) for t in ("Male", "Female", "margen R1", "Training cohort")], [("hombre", 1), ("hombre", 0), ("margen_positivo", 1), None])

    @unittest.skipUnless(os.path.exists(os.path.join(RAIZ, "salida", "relaciones", "por_articulo.jsonl")), "needs the extracted corpus (salida/)")
    def test_cada_articulo_lo_suyo(self):
        """Todo valor guardado está en su propio artículo, y sus grupos también."""
        import json, corpus
        O = {d["pmcid"]: d["extraccion"] for d in corpus.leer() if d["diseno"] == "estudios"}
        n = 0
        with open(os.path.join(RAIZ, "salida", "relaciones", "por_articulo.jsonl"), encoding="utf-8") as f:
            for o in map(json.loads, f):
                e = O.pop(o["pmcid"])
                self.assertEqual(set(o["grupos"]), {g["id"] for g in e["grupos"]})
                v = {(w["grupo"], w["valor"]) for x in e["datos"] for w in x["valores"]}
                h = {(x["grupo"], x["valor"], x["ic95"], x["categoria"], x["referencia"]) for x in e["efectos"]}
                s = {(x["grupo"], x["valor"]) for x in e["supervivencia"]}
                for x in o["cruces"]:
                    self.assertLessEqual(set(x["valores"].items()), v)
                for x in o["curvas"]:
                    self.assertLessEqual(set(x["valores"].items()), s)
                for x in o["supervivencia"]:
                    self.assertIn((x["grupo"], x["valor"], x["ic95"], x["categoria"], x["referencia"]), h)
                n += len(o["cruces"]) + len(o["supervivencia"]) + len(o["curvas"])
        self.assertFalse(O)
        self.assertGreater(n, 30000)

    def test_coeficiente(self):
        c = lambda v, p="Spearman": P.coeficiente(dict(valor=v, prueba=p))     # noqa: E731
        self.assertEqual([c("−0.02"), c("r = 0.48"), c("2.89"), c("100%"), c("0.4", "chi cuadrado")], [-.02, .48, None, None, None])


if __name__ == "__main__":
    unittest.main()
