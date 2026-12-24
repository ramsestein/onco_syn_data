# -*- coding: utf-8 -*-
"""Uniones de nombres: python -X utf8 tests/test_unificar.py"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import formato as F, unificar as U                         # noqa: E402,E401


def d(variable, nivel="", unidad="", etiqueta=""):
    return U.dato(dict(variable=variable, nivel=nivel, unidad=unidad, etiqueta=etiqueta))


class T(unittest.TestCase):
    def test_diccionario_no_cambia(self):
        for n in set(F.canonicas()) | set(U.tabla()[1]):
            self.assertEqual(U.unir(n)[0], n)

    def test_un_solo_paso(self):
        for n in U.tabla()[0]:
            o = U.unir(n)[0]
            self.assertEqual(U.unir(o)[0], o)

    def test_conserva_detalle_unidad_y_original(self):
        x = d("quimioterapia_adyuvante", "yes")
        self.assertEqual((x["variable"], x["nivel"], x["variable_original"]), ("contexto_quimioterapia", "adyuvante: yes", "quimioterapia_adyuvante"))
        self.assertEqual(d("tamano_mm")["unidad"], "mm")
        self.assertEqual(d("perdida_peso_kg", unidad="lb")["unidad"], "lb")

    def test_analisis(self):
        for t, o in (("WBC count", "leucocitos"), ("Serum CA 19-9", "ca19_9"), ("carcinoembryonic antigen (CEA)", "cea"), ("α-fetoprotein", "afp"),
                     ("urine protein", "otra_analitica"), ("pleural fluid glucose", "otra_analitica"), ("CSF WBC", "otra_analitica"),
                     ("protein", "otra_analitica"), ("urea nitrogen", "nitrogeno_ureico"), ("urea", "urea")):
            self.assertEqual(d("otra_analitica", t)["variable"], o, t)
        self.assertEqual(d("otra_analitica", "pleural fluid", etiqueta="glucose")["variable"], "otra_analitica")

    def test_analisis_de_otro_liquido_y_porcentajes(self):
        b = dict(variable="otra_analitica", etiqueta="", unidad="")
        self.assertEqual(U.dato({**b, "nivel": "pH", "cita": "arterial blood pH 7.3"})["variable"], "ph")
        self.assertEqual(U.dato({**b, "nivel": "pH", "cita": "urinalysis: pH 6.0"})["variable"], "otra_analitica")
        self.assertEqual(U.dato({**b, "nivel": "neutrophils", "unidad": "%", "cita": ""})["variable"], "neutrofilos_pct")
        self.assertEqual(U.dato({**b, "nivel": "neutrophils", "cita": ""})["variable"], "neutrofilos")
        self.assertEqual(U.dato({**b, "nivel": "PCO2", "cita": ""})["variable"], "paco2")

    def test_no_mezcla(self):
        for n in ("rechazo_agudo", "rechazo_injerto", "fusion_imagen", "reordenamiento_tcr", "amplificacion_pcr"):
            self.assertEqual(U.unir(n)[0], n)
        self.assertEqual(U.unir("sintoma_durante_tratamiento")[0], "sintoma_seguimiento")
        self.assertEqual(U.unir("sintoma_no_presente")[0], "sintoma_ausente")
        self.assertEqual(U.unir("reordenamiento_ss18")[0], "reordenamiento_genico")


if __name__ == "__main__":
    unittest.main()
