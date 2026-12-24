# -*- coding: utf-8 -*-
"""Traducción de categorías: python -X utf8 tests/test_niveles.py"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import niveles as N                                        # noqa: E402


class T(unittest.TestCase):
    def tabla(self, f, casos):
        for t, o in casos.items():
            self.assertEqual(f(t), o, t)

    def test_categorias(self):
        self.tabla(N.sexo, {"Male": "hombre", "female": "mujer", "F": "mujer", "Women": "mujer", "sexo masculino": "hombre", "Unknown": None})
        self.tabla(N.margen, {"R0": "negativo", "R1": "positivo", "R1/2": "positivo", "R2": "r2", "R1/R2": "positivo", "Positive": "positivo", "Wide": "negativo", "non-wide": None, "R0/R1": None, "Rx": None, "marginal": None})
        self.tabla(N.grado, {"High": 3.0, "low grade": 1.0, "G2": 2.0, "Grade III": 3.0, "2 or 3": 2.5, "I-II": 1.5, "intermediate": 2.0, "Unknown": None, "FNCLCC grade 3": 3.0, "III/IV": 3.5})
        self.tabla(N.extension, {"Localized": "localizado", "Distant": "metastasico", "non-metastatic": "localizado", "Metastatic": "metastasico", "Regional": "regional", "locally advanced": None})
        self.tabla(N.orden, {"Stage IIb": 2, "IV": 4, "T2b": 2, "ECOG 0–1": .5, "≥2": 2.5, "N1": 1, "stage III-IV": 3.5})
        self.tabla(N.histologia, {"DDLPS": "lipo_desdiferenciado", "Leiomyosarcoma (LMS)": "leiomiosarcoma", "Myxofibrosarcoma": "mixofibrosarcoma", "Fibrosarcoma": "fibrosarcoma", "myxoid liposarcoma": "lipo_mixoide",
                                  "UPS": "ups_mfh", "non-GIST": None, "Leiomyosarcoma or liposarcoma": None, "Others": None, "lipoma": None, "Undifferentiated pleomorphic sarcoma/MFH": "ups_mfh"})
        self.tabla(N.localizacion, {"Lower extremity": "extremidad_inferior", "Extremities": "extremidad", "Trunk": "tronco_pared", "Head and neck": "cabeza_cuello", "non-extremity": None, "Trunk/extremity": None, "retroperitoneum": "retroperitoneo_abdomen", "left thigh": "extremidad_inferior"})
        self.tabla(N.si_no, {"Yes": "si", "No": "no", "Absent": "no", "+": "si", "−": "no", "Unknown": None, "Not available": None})
        self.tabla(N.tratado, {"Radiotherapy": "si", "surgery alone": "no", "no chemotherapy": "no", "yes": "si"})

    def test_tratamientos(self):
        self.assertEqual([N.tratado(t, "radioterapia") for t in ("No/Unknown", "adjuvant RTx", "no AxRT", "surgery alone", "Unknown", "neoadjuvant radiotherapy + surgery")], ["no", "si", "no", "no", None, "si"])
        self.assertEqual([N.respuesta(t) for t in ("poor (≥10% tumour)", "≥90%", "<90%", "good responders", "Unknown")], ["mala", "buena", "mala", "buena", None])
        self.assertEqual([N.amputacion(t) for t in ("Amputation", "limb salvage", "amputation/rotationplasty")], ["si", "no", None])
        self.assertEqual(N.orden("Ⅲ/Ⅳ"), 3.5)

    def test_cortes(self):
        for c, r, o in ((">5 cm", "≤5 cm", 1), ("<65", "≥65", -1), ("5–10 cm", "<5 cm", 1), ("> 10 cm", "5-10", 1), (">60", "", 1), ("high", "low", 1), ("normal", "elevated", -1),
                        ("30.0-<35.0", "18.5-<25.0", 1), ("Unknown", "<5", None), ("4 to < 9 years", "< 4 years", 1), ("40–59 years", "", None), (">15 mitoses/10HPF", "≤15 mitoses/10HPF", 1)):
            self.assertEqual(N.mayor(c, r), o, (c, r))


if __name__ == "__main__":
    unittest.main()
