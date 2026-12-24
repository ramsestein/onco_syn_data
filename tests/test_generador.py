# -*- coding: utf-8 -*-
"""El generador con un artículo inventado cuyas relaciones se conocen."""
import os, sys, unittest
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import generador as V                                      # noqa: E402
P = V._carga("16_relaciones_por_articulo")
L = {"sexo", "grado_otro", "edad_diagnostico", "histologia_definitiva", "margenes"}


def dato(v, niv, f, **w):
    return dict(variable=v, etiqueta=v, nivel=niv, unidad="años" if v[0] == "e" else "", formato=f, momento="diagnostico", valores=[dict(grupo=g, valor=x) for g, x in w.items()], p="", ubicacion="", cita="")


def sup(g, t, v):
    return dict(grupo=g, desenlace="os", origen_tiempo="diagnostico", evento="", formato="probabilidad", tiempo=t, valor=v, unidad="años", ic95="", p="", ubicacion="", cita="")


def articulo(signo=1):
    a, b = ("80 (80)", "20 (20)") if signo > 0 else ("20 (20)", "80 (80)")
    c, d = ("20 (20)", "80 (80)") if signo > 0 else ("80 (80)", "20 (20)")
    e = dict(aplicable=True, grupo_tumoral="spb", histologias=["liposarcoma"], n_total="200", extension="", pais="", periodo_diagnostico="", fuente_registro="",
             grupos=[dict(id="total", descripcion="todos", n="200", parte_de=""), dict(id="g1", descripcion="Male", n="100", parte_de="total"), dict(id="g2", descripcion="Female", n="100", parte_de="total")],
             datos=[dato("grado_otro", "high", "n_pct", g1=a, g2=c), dato("grado_otro", "low", "n_pct", g1=b, g2=d), dato("edad_diagnostico", "", "media_de", g1="60 ± 5", g2="40 ± 5"), dato("sexo", "Male", "n_pct", total="100 (50)"), dato("sexo", "Female", "n_pct", total="100 (50)")],
             supervivencia=[sup("g1", "5", "40%"), sup("g2", "5", "80%")], efectos=[], relaciones=[])
    d = dict(pmcid="PMC0", diseno="estudios", titulo="", extraccion=e)
    return V.Articulo(d, P.articulo(d, L), L)


class Generador(unittest.TestCase):
    def test_reproduce_lo_suyo(self):
        a = articulo()
        col, D = a.generar(4000, np.random.default_rng(0))
        h = col["sexo"] == "Male"
        self.assertTrue((h == D["g1"]).all())
        self.assertAlmostEqual((col["grado_otro"][h] == "high").mean(), .8, delta=.03)
        self.assertAlmostEqual((col["grado_otro"][~h] == "high").mean(), .2, delta=.03)
        self.assertAlmostEqual(col["edad_diagnostico"][h].mean(), 60, delta=1)
        self.assertAlmostEqual(col["edad_diagnostico"][~h].mean(), 40, delta=1)
        self.assertGreater(col["os_evento"][h].mean(), col["os_evento"][~h].mean() + .1)
        self.assertNotIn("margenes", col)                     # no lo publica: queda vacío
        self.assertEqual(set(col["histologia_definitiva"]), {"liposarcoma"})

    def test_dos_articulos_opuestos_no_se_mezclan(self):
        r = []
        for s in (1, -1):
            col, _ = articulo(s).generar(4000, np.random.default_rng(0))
            h = col["sexo"] == "Male"
            r.append((col["grado_otro"][h] == "high").mean() - (col["grado_otro"][~h] == "high").mean())
        self.assertGreater(r[0], .5)
        self.assertLess(r[1], -.5)

    def test_no_sarcoma(self):
        self.assertEqual([V.sarcoma(t) for t in ("healthy control", "carcinosarcoma", "breast cancer", "Leiomyosarcoma", "benign lipoma", "clear cell sarcoma", "g1")], [False, True, False, True, False, True, True])


if __name__ == "__main__":
    unittest.main()
