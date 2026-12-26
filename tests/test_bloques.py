"""La línea de tiempo: bloques puestos a mano encima de lo que arma el director."""
import unittest

import numpy as np
import test_servidor
from apoyo import analisis
from test_efectos import CAPA

from showled import edicion, show, visible
from showled.compositor import Compositor

BASE = {"efecto": "explosion", "cuando": {"cada": 1}, "donde": "las dos", "color": "blanco", "fuerza": 1}


def mio(pista, desde, hasta, id="m1", **k):
    return {"id": id, "pista": pista, "desde": desde, "hasta": hasta, **BASE, **k}


def vacio(pista, desde, hasta, id="v1"):
    return {"id": id, "pista": pista, "desde": desde, "hasta": hasta, "vacio": True}


class Documento(unittest.TestCase):
    AUTO = [{"id": "0", "nombre": "BOMBO", "papel": "base", "apagada": False, "bloques": [{"id": "0-0", "desde": 0.0, "hasta": 10.0}, {"id": "0-1", "desde": 10.0, "hasta": 20.0}]}]

    def bloques(self, *propios, pista="0"):
        return [(b["id"], b["desde"], b["hasta"], b.get("de")) for b in next(p for p in show.encimar(self.AUTO, show.propios(list(propios), 100)) if p["id"] == pista)["bloques"]]

    def test_tapa_recorta_y_parte(self):
        self.assertEqual(self.bloques(), [("0-0", 0, 10, None), ("0-1", 10, 20, None)])
        self.assertEqual(self.bloques(mio("0", 8, 12)), [("0-0", 0, 8, [0, 10]), ("m1", 8, 12, None), ("0-1@12", 12, 20, [10, 20])])
        self.assertEqual(self.bloques(vacio("0", 2, 4)), [("0-0", 0, 2, [0, 10]), ("0-0@4", 4, 10, [0, 10]), ("0-1", 10, 20, None)])
        self.assertEqual(self.bloques(mio("mios_a", 1, 2), pista="mios_a"), [("m1", 1, 2, None)])
        self.assertEqual(self.AUTO[0]["bloques"][0]["hasta"], 10)  # lo del director no se modifica

    def test_el_que_se_pone_despues_manda(self):
        p = show.propios([mio("0", 0, 10), mio("0", 4, 6, "m2"), mio("1", 4, 6, "m3")], 100)
        self.assertEqual([(b["id"], b["desde"], b["hasta"]) for b in p], [("m1", 0, 4), ("m2", 4, 6), ("m1@6", 6, 10), ("m3", 4, 6)])
        self.assertEqual(show.propios(p, 100), p)  # guardar y reabrir

    def test_invalidos(self):
        for mal in (mio("otra", 0, 1), mio("0", 3, 2), mio("0", 0, 1, cuando={"cada": 3}), mio("0", 0, 1, efecto="../x"), vacio("0", 2, 2), {"pista": "0"}):
            with self.assertRaises(ValueError):
                edicion.limpiar({"bloques": [mal]}, 100)
        with self.assertRaises(ValueError):
            edicion.limpiar({"bloques": [mio("0", 0, 1), mio("1", 0, 1)]}, 100)
        for mal in ({"otra": {"apagada": True}}, {"fondo": 3}):
            with self.assertRaises(ValueError):
                edicion.limpiar({"pistas": mal}, 100)
        self.assertEqual(edicion.limpiar({"pistas": {"fondo": {"apagada": True}, "remate": {"apagada": False}}}, 100)["pistas"], {"fondo": {"apagada": True}})


class EnElShow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cancion = {**analisis(), "show": "nuevo"}
        cls.c = Compositor(cls.cancion, CAPA)
        cls.drop = next(f for f in cls.c.show["frases"] if f["tipo"] == "drop")

    def con(self, *bloques, **k):
        return Compositor({**self.cancion, "bloques": show.propios(list(bloques), self.cancion["duration"]), **k}, CAPA)

    def test_solo_cambia_donde_se_toco(self):
        a, b = self.drop["desde"] + 2, self.drop["desde"] + 5
        c = self.con(mio("0", a, b))
        for t in np.arange(1, self.cancion["duration"], 1.7):
            if not a - 0.1 <= t <= b + 0.1:
                np.testing.assert_array_equal(c.render(t), self.c.render(t))
        self.assertTrue(any(np.abs(c.render(t) - self.c.render(t)).max() > 0.2 for t in np.arange(a, b, 0.1)))

    def test_trabar_lo_automatico_no_cambia_nada(self):
        auto = next(p for p in self.c.auto if p["id"] == "0")["bloques"]
        b = next(b for b in auto if b["desde"] >= self.drop["desde"])
        c = self.con({**b, "id": "t", "pista": "0"})
        for t in np.arange(b["desde"], b["hasta"], 0.31):
            np.testing.assert_array_equal(c.render(t), self.c.render(t))

    def test_otra_version_no_toca_lo_trabado(self):
        m = [mio("0", self.drop["desde"], self.drop["desde"] + 4), vacio("fondo", 0, 30), mio("mios_a", 3, 8, "m2", efecto="cometa", cuando={"una": True})]
        for estilo in ("fluido", "fiesta"):
            c = self.con(*m, armado={"estilo": estilo, "semilla": 5, "energia": "fuerte"})
            hay = [(p["id"], b["desde"], b["hasta"], b["efecto"]) for p in c.show["pistas"] for b in p["bloques"] if b["trabado"]]
            self.assertCountEqual(hay, [("0", self.drop["desde"], self.drop["desde"] + 4, "explosion"), ("mios_a", 3, 8, "cometa")])
            self.assertIsNone(c.activo(next(p for p in c.pistas if p["id"] == "fondo"), 10))

    def test_lo_que_no_se_ve_y_lo_puesto_a_mano(self):
        """Trabar no se saltea el corte del espectrograma; lo agregado en Míos, o repetido al ritmo, se ve siempre."""
        a = self.drop["desde"]
        nada = {**self.cancion, "visible": {"fps": 50, **{b: [0] * int(self.cancion["duration"] * 50) for b in (*visible.BANDAS, "cubre")}}}
        c = Compositor(nada, CAPA)
        trabados = [{**b, "id": f"t{p['id']}{k}", "pista": p["id"]} for p in c.auto for k, b in enumerate(p["bloques"])]
        d = Compositor({**nada, "bloques": show.propios(trabados, nada["duration"])}, CAPA)
        for t in np.arange(1, nada["duration"], 3.1):
            np.testing.assert_allclose(d.render(t), c.render(t), atol=1e-9)
        for uno in (mio("mios_a", a, a + 4, cuando={"una": True}, efecto="cometa"), mio("3", a, a + 4)):
            d = Compositor({**nada, "bloques": [{**uno, "tamano": "normal", "sentido": 1}]}, CAPA)
            self.assertGreater(max(d.render(t).max() for t in np.arange(a, a + 3, 0.1)), 0.4)
        self.assertEqual({p["id"] for p in c.auto} | set(show.MIAS), set(show.PISTAS))  # si el director suma una pista, que se pueda editar

    def test_un_pedazo_sigue_por_donde_iba(self):
        carga = next(b for p in self.c.auto if p["id"] == "transicion" for b in p["bloques"] if b["efecto"] == "carga")
        medio = (carga["desde"] + carga["hasta"]) / 2
        c = self.con(vacio("transicion", medio - 1, medio))
        t = medio + 0.5
        np.testing.assert_array_equal(c.render_solo(t, "transicion"), self.c.render_solo(t, "transicion"))
        self.assertEqual(c.render_solo(medio - 0.5, "transicion").max(), 0)

    def test_cualquier_cuando_en_cualquier_pista(self):
        a = self.drop["desde"]
        for pista in ("0", "1", "9", "3", "remate", "transicion", "apagon", "fondo", "hueco", "mios_b"):
            for cuando in ({"una": True}, {"cada": 0.5}, {"golpe": "redoble", "separa": 0}, {"sonido": 3}, {"sonido": None}):
                c = self.con(mio(pista, a, a + 4, cuando=cuando))
                self.assertTrue(all(np.isfinite(c.render(t)).all() for t in np.arange(a, a + 4, 0.23)), (pista, cuando))

    def test_cada_tantos_pulsos(self):
        a = self.drop["desde"]
        c = self.con(mio("mios_a", a, a + 8, cuando={"cada": 4}))
        t = np.arange(a, a + 8, 0.02)
        luz = np.array([c.render_solo(x, "mios_a").sum() for x in t])
        prende = t[1:][(luz[1:] > 5) & (luz[:-1] <= 5)]
        np.testing.assert_allclose(np.diff(prende), 4 * c.periodo, atol=0.05)

    def test_un_efecto_que_ya_no_esta(self):
        c = self.con(mio("mios_a", 5, 9, efecto="mio_borrado"))
        np.testing.assert_array_equal(c.render(6), self.c.render(6))

    def test_nunca_mas_de_tres_destellos_grandes_por_segundo(self):
        """Ni repitiendo muy seguido, ni con muchos bloques cortos, ni sumando dos pistas."""
        a = self.drop["desde"]
        fuerte = {"donde": "las dos", "fuerza": 1.5, "tamano": "fuerte"}
        cortos = [mio("mios_a", a + 0.15 * k, a + 0.15 * k + 0.1, f"c{k}", **fuerte) for k in range(30)]
        casos = {f"{e} {q}": [mio("mios_a", a, a + 5, efecto=e, cuando={"cada": q}, **fuerte)] for e in ("explosion", "portazo") for q in (0.25, 0.5, 1)}
        casos |= {"cortos": cortos, "dos pistas": [mio("mios_a", a, a + 5, efecto="explosion", cuando={"cada": 0.5}, **fuerte), mio("0", a, a + 5, "m2", efecto="portazo", cuando={"golpe": "platillos", "separa": 0}, **fuerte)]}
        t = np.arange(a, a + 5, 0.025)
        for nombre, bloques in casos.items():
            c = self.con(*bloques)
            luz = np.array([c.render(x).max(axis=1) for x in t])
            for d in range(2):
                llena = (luz[:, CAPA.dev == d] > 0.4).mean(axis=1) > 0.8
                prende = t[1:][llena[1:] & ~llena[:-1]]
                self.assertLessEqual(max([((prende >= x) & (prende < x + 1)).sum() for x in prende], default=0), 3, (nombre, d))

    def test_pista_apagada(self):
        c = self.con(pistas={"fondo": {"apagada": True}})
        self.assertTrue(next(p for p in c.pistas if p["id"] == "fondo")["apagada"])
        self.assertGreater(c.render_solo(5, "fondo").max(), 0)  # sola se puede ver igual

    def test_luces(self):
        a = self.drop["desde"]
        x = self.con(mio("mios_a", a + 2, a + 4)).luces(["mios_a", "nada", "0"], a, a + 8, 80)
        self.assertEqual(x.shape, (3, 2, 80, 3))
        self.assertEqual((x[0, :, :20].max(), x[0, :, 41:].max(), x[1].max()), (0, 0, 0))
        self.assertGreater(min(x[0, 0, 20:40].max(), x[2].max()), 80)
        self.c.luces(["0"], self.cancion["duration"] - 1, self.cancion["duration"] + 5, 10)


class Servidor(test_servidor.Servidor):
    async def test_ida_y_vuelta(self):
        await self.abrir()
        id = self.id
        c = await self.pedir("GET", f"/api/songs/{id}")
        self.assertIsNone(c["auto"])
        await self.pedir("GET", f"/api/songs/{id}/luces?pistas=0&desde=0&hasta=5&n=10", 400)
        e = {**c["edicion"], "show": "nuevo", "bloques": [mio("mios_a", 2, 6)], "pistas": {"fondo": {"apagada": True}}}
        c = await self.pedir("POST", f"/api/songs/{id}", json={"edicion": e})
        self.assertEqual([b["id"] for b in c["edicion"]["bloques"]], ["m1"])
        self.assertTrue(any(p["bloques"] for p in c["auto"]))
        self.assertFalse(any(b["id"] == "m1" for p in c["auto"] for b in p["bloques"]))
        e["armado"] = {**c["edicion"]["armado"], "semilla": 4}
        c2 = await self.pedir("POST", f"/api/songs/{id}", json={"edicion": e})
        self.assertEqual(c2["edicion"]["bloques"], c["edicion"]["bloques"])
        r = await self.c.get(f"/api/songs/{id}/luces?pistas=mios_a,fondo&desde=0&hasta=8&n=40")
        x = np.frombuffer(await r.read(), np.uint8)
        self.assertEqual((r.status, x.size), (200, 2 * 1 * 40 * 3))
        self.assertGreater(x[:120].max(), 80)
        for mal in ("pistas=0&desde=5&hasta=1&n=10", "pistas=0&desde=0&hasta=5&n=99999", "pistas=0&desde=nan&hasta=5&n=9", "desde=0"):
            await self.pedir("GET", f"/api/songs/{id}/luces?{mal}", 400)


for heredada in [n for n in dir(test_servidor.Servidor) if n.startswith("test_")]:
    setattr(Servidor, heredada, None)

if __name__ == "__main__":
    unittest.main()
