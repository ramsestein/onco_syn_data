# -*- coding: utf-8 -*-
import importlib.util, os, sys, unittest
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = importlib.util.spec_from_file_location("s20", os.path.join(RAIZ, "scripts", "20_generar_casos.py"))
C = importlib.util.module_from_spec(s)
s.loader.exec_module(C)


class Casos(unittest.TestCase):
    def test_variante_conserva_lo_que_define(self):
        f = dict(sexo="F", histologia_definitiva="MPNST", edad_diagnostico=17.0, edad_otro_momento=19.0, tamano_cm=10.0, tamano_radiologico_cm=8.0, dosis_total_gy=50.0, numero_fracciones=25.0, os_meses=20.0, os_evento=1.0, sodio=137.0, hallazgo_imagen="mass of 10 x 5 cm, T2 signal, 3 nodes")
        g = np.random.default_rng(0)
        for _ in range(300):
            v = C.variante(f, g)
            for k in ("sexo", "histologia_definitiva", "dosis_total_gy", "numero_fracciones", "os_evento"):
                self.assertEqual(v[k], f[k])
            self.assertLess(v["edad_diagnostico"], 18)
            self.assertAlmostEqual(v["edad_otro_momento"] - v["edad_diagnostico"], 2)
            self.assertAlmostEqual(v["tamano_cm"] / v["tamano_radiologico_cm"], 1.25)
            self.assertTrue(7 < v["tamano_cm"] < 13)
            self.assertTrue(134 < v["sodio"] < 140)
            self.assertTrue(v["hallazgo_imagen"].endswith("cm, T2 signal, 3 nodes") and abs(float(v["hallazgo_imagen"].split()[2]) - v["tamano_cm"]) < .6, v["hallazgo_imagen"])
        self.assertNotEqual(C.variante(f, g)["tamano_cm"], 10)

    def test_fechas_y_tiempos(self):
        self.assertEqual([C.sin_fecha(t).strip() for t in ("12 March 2021", "in July 2021", "March 5, 2020", "2021-03-12", "stage 2 in 2019", "seen March 15 again", "may 2 cm")], ["2021", "in 2021", "2020", "2021", "stage 2 in 2019", "seen  again", "may 2 cm"])
        self.assertEqual([C.meses("2", "years"), C.meses("18 months", ""), C.meses("alive", "")], [24, 18, None])


if __name__ == "__main__":
    unittest.main()
