import unittest

import apoyo  # noqa: F401
from showled.sources import motivo_youtube, origen_youtube


class YouTube(unittest.TestCase):
    def test_mismo_video_con_distintos_links(self):
        for url in ("https://youtu.be/abc123?si=x", "https://www.youtube.com/watch?v=abc123&t=9",
                    "https://youtube.com/shorts/abc123", " https://music.youtube.com/watch?v=abc123 "):
            self.assertEqual(origen_youtube(url), "yt:abc123")

    def test_links_que_no_son_un_video(self):
        for url in ("", "hola", "https://example.com/watch?v=a", "https://www.youtube.com/@canal", "file:///c:/x"):
            with self.assertRaises(ValueError):
                origen_youtube(url)

    def test_motivos_en_castellano(self):
        m = motivo_youtube("ERROR: [youtube] x: Sign in to confirm you’re not a bot. Use --cookies")
        self.assertIn("iniciar sesión", m)
        self.assertNotIn("cookies", m)
        self.assertIn("raro", motivo_youtube("ERROR: algo raro"))


if __name__ == "__main__":
    unittest.main()
