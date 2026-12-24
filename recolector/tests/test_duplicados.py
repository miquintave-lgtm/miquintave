"""python -m unittest discover -s tests   (desde la carpeta recolector/)"""
import unittest

from recolector.duplicados import formar_grupos


def anuncio(id, **k):
    base = {"id": id, "portal": id.split(":")[0], "operacion": "venta", "precio": 100000, "habitaciones": 3,
            "banos": 2, "m2_construccion": 100, "m2_terreno": None, "estado": "Lara", "ciudad": "Barquisimeto",
            "sector": "Centro", "lat": 10.07, "lon": -69.32, "primera_vez_visto": "2026-12-01", "grupo_id": None}
    return {**base, **k}


def fotos(id, *huellas):
    return [{"propiedad_id": id, "huella": h} for h in huellas]


F1, F2 = "71a3cf780a0b3f1f", "666c0d1c1e564d43"


def grupos(props, huellas=()):
    return sorted(sorted(p["id"] for p in g) for g in formar_grupos(props, list(huellas)))


class Duplicados(unittest.TestCase):
    def test_misma_casa_en_dos_portales_por_ubicacion(self):
        self.assertEqual(grupos([anuncio("a:1"), anuncio("b:1", precio=102000)]), [["a:1", "b:1"]])

    def test_misma_casa_en_dos_portales_por_fotos(self):
        props = [anuncio("a:1", lat=None, lon=None), anuncio("b:1", precio=108000, m2_construccion=95)]
        self.assertEqual(grupos(props, fotos("a:1", F1, F2) + fotos("b:1", F1, F2)), [["a:1", "b:1"]])

    def test_no_encadena(self):
        # Cada uno se parece al siguiente, pero el primero y el último ya son propiedades distintas.
        props = [anuncio(f"a:{i}", precio=round(100000 * 1.04 ** i)) for i in range(6)]
        self.assertTrue(all(len(g) <= 2 for g in grupos(props)))

    def test_punto_por_defecto_no_une(self):
        props = [anuncio(f"a:{i}", sector=f"Sector {i}") for i in range(5)]
        self.assertEqual(len(grupos(props)), 5)

    def test_punto_por_defecto_une_identicos(self):
        props = [anuncio(f"a:{i}", sector=f"Sector {i}") for i in range(4)] + [anuncio("a:9", sector="Sector 0")]
        self.assertIn(["a:0", "a:9"], grupos(props))

    def test_fotos_iguales_no_unen_unidades_distintas(self):
        h = [f for i in "abcd" for f in fotos(f"p:{i}", F1, F2)]
        props = [anuncio("p:a"), anuncio("p:b", m2_construccion=60, precio=60000),
                 anuncio("p:c", operacion="alquiler", precio=700), anuncio("p:d", estado="Zulia", ciudad="Maracaibo")]
        self.assertEqual(len(grupos(props, h)), 4)


if __name__ == "__main__":
    unittest.main()
