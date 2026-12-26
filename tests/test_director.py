"""El director: frases, identidad de cada sonido, estilos, diálogo, remates y otra versión."""
import unittest

import numpy as np
from apoyo import analisis

from showled import director, show
from showled.compositor import Compositor
from showled.config import DEFAULT_CONFIG
from showled.edicion import VACIA, limpiar
from showled.efectos import DE_FABRICA, se_desplaza
from showled.layout import Layout
from showled.musica import Musica

CAPA = Layout(DEFAULT_CONFIG["devices"])
CANCION = {**analisis(), "paleta": {"principal": "#8a2be2", "tipo": "acento"}}
M = Musica(CANCION, CAPA)


def armar(estilo="concierto", semilla=1, energia="normal", editadas=None, m=M):
    return director.armar(m, estilo, semilla, energia, editadas)


def bloques(s, pista):
    return next((p["bloques"] for p in s["pistas"] if p["id"] == pista), [])


class Frases(unittest.TestCase):
    def test_cubren_todo_y_van_con_el_pulso(self):
        self.assertEqual((M.frases[0]["desde"], M.frases[-1]["hasta"]), (0, CANCION["duration"]))
        inicios = {s["start"] for s in CANCION["sections"]}
        for a, b in zip(M.frases, M.frases[1:]):
            self.assertEqual(a["hasta"], b["desde"])
            if b["desde"] not in inicios:
                self.assertLess(min(abs(x - b["desde"]) for x in CANCION["beats"]), 0.001)
        for f in M.frases:
            self.assertTrue(0 <= f["energia"] <= 4)
            self.assertLess(f["hasta"] - f["desde"], 48.5 * M.periodo)
        self.assertTrue(all(f["energia"] == 4 for f in M.frases if f["tipo"] == "drop"))
        self.assertTrue(all(f["energia"] <= 1 for f in M.frases if f["tipo"] in ("calma", "final")))


class Identidad(unittest.TestCase):
    def test_un_efecto_por_sonido_en_todo_el_tema(self):
        for estilo in director.ESTILOS:
            s = armar(estilo)
            usados = [{b["efecto"] for b in bloques(s, str(i))} for i in range(10) if bloques(s, str(i))]
            self.assertTrue(all(len(u) == 1 for u in usados), estilo)
            voces = [next(iter({b["efecto"] for b in bloques(s, str(i))})) for i in (3, 4, 5, 6, 8)]
            self.assertEqual(len(set(voces)), 5, estilo)
            colores = [{b["color"] for b in bloques(s, str(i))} for i in range(10) if bloques(s, str(i))]
            self.assertTrue(all(len(c) == 1 for c in colores))

    def test_lo_elegido_a_mano_manda(self):
        mano = {"3": {"efecto": "eco", "donde": "monitor", "tamano": "fuerte", "color": "#00ff00"}, "1": {"encendida": False}}
        for estilo in director.ESTILOS:
            for semilla in (1, 2, 5):
                s, libre = armar(estilo, semilla, editadas=mano), armar(estilo, semilla)
                self.assertEqual({(b["efecto"], b["donde"], b["tamano"], b["color"]) for b in bloques(s, "3")}, {("eco", "monitor", "fuerte", "#00ff00")})
                self.assertTrue(next(p for p in s["pistas"] if p["id"] == "1")["apagada"])
                self.assertEqual(bloques(s, "4"), bloques(libre, "4"), "editar uno no cambia a los demás")


class Version(unittest.TestCase):
    def test_repetible_y_otra_version_cambia(self):
        for estilo in director.ESTILOS:
            self.assertEqual(armar(estilo, 3), armar(estilo, 3))
            for n in range(1, 8):
                quien = [[p["efecto"] for p in director.identidades(M, director.ESTILOS[estilo], x, None)] for x in (n, n + 1)]
                self.assertNotEqual(*quien, (estilo, n))

    def test_los_estilos_se_distinguen(self):
        t = np.arange(20, 90, 0.35)
        fs = {e: np.array([Compositor({**CANCION, "armado": {"estilo": e, "semilla": 1, "energia": "normal"}}, CAPA).render(x) for x in t]) for e in director.ESTILOS}
        self.assertEqual(set(fs), {"concierto", "fluido", "minimo", "fiesta"})
        nombres = list(fs)
        for i, a in enumerate(nombres):
            for b in nombres[i + 1:]:
                self.assertGreater(np.abs(fs[a] - fs[b]).mean(), 0.03, (a, b))
        self.assertLess(fs["minimo"].mean(), 0.8 * fs["concierto"].mean())

    def test_energia(self):
        luz = [np.mean([Compositor({**CANCION, "armado": {"estilo": "concierto", "semilla": 1, "energia": e}}, CAPA).render(x) for x in np.arange(56, 80, 0.4)])
               for e in ("suave", "normal", "fuerte")]
        self.assertTrue(luz[0] < luz[1] < luz[2], luz)


class Composicion(unittest.TestCase):
    def test_dialogo_en_la_estrofa_y_juntas_en_el_drop(self):
        s = armar()
        donde = lambda tipo: {b["donde"] for f in M.frases if f["tipo"] == tipo for b in bloques(s, "3") if f["desde"] <= b["desde"] < f["hasta"]}
        self.assertEqual(donde("drop"), {"las dos"})
        self.assertEqual(donde("estrofa"), {"tv", "monitor"})
        self.assertEqual(len(donde("calma")), 1)
        self.assertNotIn("las dos", donde("calma"))

    def test_con_una_sola_tira_no_hay_dialogo(self):
        for devices in ([{"leds": 60}], [{"leds": 30, "tipo": "linea"}]):
            L = Layout(devices)
            s = armar(m=Musica(CANCION, L))
            self.assertEqual({b["donde"] for p in s["pistas"] for b in p["bloques"]}, {"las dos"})
            c = Compositor(CANCION, L)
            self.assertTrue(all(np.max([c.render(t + x) for x in np.arange(0, 2, 0.1)]) > 0.1 for t in range(15, 75, 4)))

    def test_remate_al_final_de_las_frases_fuertes(self):
        remates = bloques(armar(), "remate")
        self.assertTrue(remates)
        cortes = {f["hasta"] for f in M.frases if f["energia"] >= 3}
        self.assertTrue(all(b["hasta"] in cortes and abs(b["hasta"] - b["desde"] - 2 * M.periodo) < 0.01 for b in remates))

    def test_donde_hay_bateria_manda_la_bateria(self):
        for estilo in director.ESTILOS:
            s = armar(estilo)
            voz = lambda tipo: max(b["fuerza"] for f in M.frases if f["tipo"] == tipo for b in bloques(s, "3") if f["desde"] <= b["desde"] < f["hasta"])
            bombo = min(b["fuerza"] for f in M.frases if f["tipo"] == "drop" for b in bloques(s, "0") if f["desde"] <= b["desde"] < f["hasta"])
            self.assertGreater(bombo, 1.3 * voz("drop"), estilo)
            self.assertGreater(voz("calma"), voz("drop"), f"{estilo}: sin batería, la melodía pasa adelante")

    def test_la_luz_sube_en_cada_golpe(self):
        drop = next(f for f in M.frases if f["tipo"] == "drop")
        for estilo in director.ESTILOS:
            c = Compositor({**CANCION, "armado": {"estilo": estilo, "semilla": 1, "energia": "normal"}}, CAPA)
            for nombre, tira in (("bombo", 0), ("redoble", 1)):
                luz = lambda t: c.render(t)[CAPA.dev == tira].max(axis=1).mean()
                golpes = [g[0] for g in M.golpes[nombre] if drop["desde"] + 4 * M.periodo < g[0] < drop["hasta"] - 2 * M.periodo]
                sube = [max(luz(t + x) for x in (0.01, 0.04, 0.07, 0.1)) > 1.2 * np.mean([luz(t - x) for x in (0.15, 0.11, 0.07)]) for t in golpes]
                self.assertGreater(np.mean(sube), 0.7, (estilo, nombre))

    def test_menos_golpes_cuando_hay_menos_energia(self):
        separa = lambda e: {b["cuando"]["separa"] for f in M.frases if f["energia"] == e for b in bloques(armar(), "0") if f["desde"] <= b["desde"] < f["hasta"]}
        self.assertLess(max(separa(4)), min(separa(2)))
        for n in (1, 2, 4):
            t = [M.golpe("bombo", x, n)[0] for x in np.arange(56, 80, 0.01)]
            cortes = np.flatnonzero(np.diff(t) < 0) * 0.01
            self.assertGreaterEqual(np.diff(cortes).min(), n * M.periodo * 0.85)

    def test_mas_de_la_mitad_de_la_luz_se_desplaza(self):
        c, mueve, total = Compositor(CANCION, CAPA), 0.0, 0.0
        for t in np.arange(14, 135, 0.31):
            for p in c.pistas:
                if not p["apagada"] and (h := c._pista(p, t, *c._donde(t))):
                    luz = float((h[0] * h[1].max(1)).sum())
                    total += luz
                    mueve += luz * se_desplaza(DE_FABRICA[c.activo(p, t)["efecto"]]["receta"])
        self.assertGreater(mueve / total, 0.5)

    def test_canciones_raras(self):
        a = CANCION
        nada = {**a, "kicks": [], "snares": [], "hats": [], "voices": {**a["voices"], "highs": [], "labels": [-1] * len(a["voices"]["labels"])}}
        breve = {**a, "sections": [{"start": 0.0, "end": 1.0, "type": "drop", "group": 0, "level": .5}, {"start": 1.0, "end": a["duration"], "type": "coro", "group": 0, "level": .5}]}
        for x in (nada, breve):
            for estilo in director.ESTILOS:
                s = armar(estilo, m=Musica(x, CAPA))
                self.assertEqual(show.limpiar(s, a["duration"]), s)
        self.assertEqual(armar("borrado"), armar("concierto"))


class Edicion(unittest.TestCase):
    def test_guarda_el_armado(self):
        self.assertEqual(VACIA["armado"], {"estilo": "concierto", "semilla": 1, "energia": "normal"})
        x = {"estilo": "fiesta", "semilla": 12, "energia": "fuerte"}
        self.assertEqual(limpiar({"armado": x}, 100)["armado"], x)
        for mal in ({"estilo": "../x"}, {"semilla": 1.5}, {"semilla": "2"}, {"semilla": 0}, {"energia": "x"}, []):
            with self.assertRaises(ValueError, msg=mal):
                limpiar({"armado": mal}, 100)
        limpiar({}, 100)["armado"]["semilla"] = 9
        self.assertEqual(VACIA["armado"]["semilla"], 1)


if __name__ == "__main__":
    unittest.main()
