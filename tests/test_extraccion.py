# -*- coding: utf-8 -*-
"""python tests/test_extraccion.py  (sin red ni API)"""
import csv, json, os, sys, unittest
import xml.etree.ElementTree as ET
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
import articulo as A, comprobar as C, deepseek as DS, formato as F         # noqa: E401,E402


def tabla(x):
    return A.rejilla(ET.fromstring("<table>" + x + "</table>"))


class Lectura(unittest.TestCase):
    def test_colspan(self):
        self.assertEqual(tabla("<tr><th/><th colspan='2'>OS</th></tr><tr><td>x</td><td>1</td><td>2</td></tr>"),
                         [["", "OS", "OS"], ["x", "1", "2"]])

    def test_rowspan(self):
        self.assertEqual(tabla("<tr><td rowspan='2'>Edad</td><td>a</td><td>1</td></tr><tr><td>b</td><td>2</td></tr>"),
                         [["Edad", "a", "1"], ["Edad", "b", "2"]])

    def test_rowspan_final_y_mixto(self):
        self.assertEqual(tabla("<tr><td>a</td><td rowspan='3' colspan='2'>z</td></tr><tr><td>b</td></tr><tr><td>c</td></tr>"),
                         [["a", "z", "z"], ["b", "z", "z"], ["c", "z", "z"]])

    def test_rowspan_no_cruza_cabecera(self):
        self.assertEqual(tabla("<thead><tr><th>a</th><th rowspan='2'>b</th></tr></thead><tbody><tr><td>1</td><td>2</td></tr></tbody>"),
                         [["a", "b"], ["1", "2"]])

    def test_fila_ancha_consume_arrastre(self):
        self.assertEqual(tabla("<tr><td>a</td><td rowspan='2'>p</td></tr><tr><td colspan='2'>Sexo</td></tr><tr><td>1</td><td>2</td></tr>"),
                         [["a", "p"], ["Sexo", "Sexo"], ["1", "2"]])

    def test_superindice(self):
        self.assertEqual(A.txt(ET.fromstring("<td>12<sup>2</sup></td>")), "12^2")

    def test_no_pierde_texto_tras_figura(self):
        self.assertEqual(A.txt(ET.fromstring("<p>a <fig>F</fig>b</p>"), {"fig"}), "a b")


class Comprobacion(unittest.TestCase):
    D = C.norma("Male | 34 (53.1%) | 20 (40%)\nMedian OS was 62 months (95% CI 50–71).")

    def test_correcto(self):
        self.assertEqual(C.avisos(self.D, ["34 (53.1%)"], "Male | 34 (53.1%)", "g1", {"g1"}), [])
        self.assertEqual(C.avisos(self.D, ["62", "50-71"], "Median OS was 62 months (95% CI 50-71)"), [])

    def test_cita_inventada(self):
        self.assertIn("la cita no aparece en el artículo", C.avisos(self.D, ["34"], "Men: 34"))

    def test_misma_cifra_escrita_de_otra_forma(self):
        doc = C.norma("insured | 1,106 (82.91) | iii | 20 (35, 7%)")
        self.assertEqual(C.avisos(doc, ["1106 (82.91)"], "Insured | 1,106 (82.91)"), [])
        self.assertEqual(C.avisos(doc, ["20 (35,7%)"], "III | 20 (35, 7%)"), [])
        self.assertTrue(C.avisos(doc, ["1107"], "Insured | 1,106 (82.91)"))
        self.assertTrue(C.avisos(C.norma("a 5 y b 15"), ["5"], "b 15"))

    def test_cita_de_dos_filas_unidas(self):
        doc = C.norma("| yes | 5 | 3 |\n| no | 7 | 1 |")
        self.assertEqual(C.avisos(doc, ["5"], "yes | 5 | 3 ; no | 7 | 1"), [])
        self.assertTrue(C.avisos(doc, ["5"], "yes | 5 | 1 ; no | 7 | 1"))

    def test_cifra_inventada(self):
        self.assertTrue(any("ausente" in a for a in C.avisos(self.D, ["3"], "Male | 34")))      # 3 no es parte de 34
        self.assertTrue(any("ausente" in a for a in C.avisos(self.D, ["53"], "Male | 34")))     # 53 no es 53.1

    def test_cifra_de_otra_fila(self):
        self.assertIn("la cita no contiene la cifra", C.avisos(self.D, ["62"], "Male | 34 (53.1%)"))

    def test_grupo(self):
        self.assertIn("grupo sin definir: g9", C.avisos(self.D, ["34"], "Male | 34", "g9", {"g1"}))


class HoraPunta(unittest.TestCase):
    def test_horas(self):
        from datetime import datetime, timezone
        h = lambda d, hh, mm=0: DS.hora_punta(datetime(2026, 12, d, hh, mm, tzinfo=timezone.utc))      # noqa: E731
        self.assertEqual([h(23, 0, 59), h(23, 1), h(23, 3, 59), h(23, 4), h(23, 6), h(23, 9, 59), h(23, 10), h(26, 7)],
                         [False, True, True, False, True, True, False, False])          # el 26 es sábado


class Validador(unittest.TestCase):
    E = F.O(a=F.S, b=F.E("x", "no_consta"), c=F.L(F.O(d=F.S)))

    def test_valido_y_arreglos_inocuos(self):
        d = {"a": 3, "b": None, "c": [{"d": "q", "sobra": 1}]}
        self.assertEqual(DS.errores(d, self.E), [])
        self.assertEqual(d, {"a": "3", "b": "no_consta", "c": [{"d": "q"}]})

    def test_detecta(self):
        self.assertEqual(len(DS.errores({"a": "", "b": "z", "c": [{}]}, self.E)), 2)
        self.assertEqual(len(DS.errores({"a": "", "b": "x", "c": {}}, self.E)), 1)

    def test_alias(self):
        d, e = {"a": "DFS"}, F.O(a=F.E("os", "dfs_rfs"))
        self.assertEqual((DS.errores(d, e), d), ([], {"a": "dfs_rfs"}))

    def test_reparar(self):
        d = {"a": "", "b": "z", "c": []}
        self.assertEqual((DS.reparar_enums(d, self.E), d["b"]), (1, "no_consta"))


class Formato(unittest.TestCase):
    def test_sinonimos_apuntan_a_la_lista(self):
        of = set(F.canonicas())
        for n, o in F.sinonimos().items():
            self.assertIn(o, of)
            self.assertNotIn(n, of)

    def test_reglas_del_esquema(self):
        def mira(n):
            if isinstance(n, dict):
                self.assertFalse({"anyOf", "oneOf", "nullable", "minimum", "maximum"} & set(n))
                if n.get("type") == "object":
                    self.assertIs(n["additionalProperties"], False)
                    self.assertEqual(n["required"], list(n["properties"]))
                for v in n.values():
                    mira(v)
            elif isinstance(n, list):
                for v in n:
                    mira(v)
        for partes in F.PARTES.values():
            for p in partes:
                mira(p)

    @unittest.skipUnless(os.path.exists(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv")), "needs the downloaded corpus (data/)")
    def test_muestra(self):
        with open(os.path.join(RAIZ, "config", "muestra_revision.csv"), encoding="utf-8") as f:
            m = list(csv.DictReader(f))
        with open(os.path.join(RAIZ, "data", "elegibilidad", "articulos.csv"), encoding="utf-8") as f:
            ok = {r["pmcid"] for r in csv.DictReader(f) if r["estado"].startswith("elegible")}
        self.assertEqual((len(m), len({r["pmcid"] for r in m}), sum(r["tanda"] == "1" for r in m)), (80, 80, 20))
        self.assertTrue(all(r["pmcid"] in ok for r in m))
        for r in m:                                        # los 80 se leen y tienen texto
            self.assertGreater(len(A.texto(A.leer(os.path.join(RAIZ, "data", "xml", r["pmcid"] + ".xml")))), 2000, r["pmcid"])


if __name__ == "__main__":
    unittest.main()
