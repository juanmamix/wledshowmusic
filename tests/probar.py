"""Prueba de punta a punta sin tiras: sube un tema sintético, "reproduce" y mide lo que sale por DDP.

    python tests/probar.py
"""
import asyncio
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from aiohttp import ClientSession, FormData, web

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import sim_wled  # noqa: E402
import tema_de_prueba  # noqa: E402
from showled.server import make_app  # noqa: E402

BASE = "http://127.0.0.1:8799"


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        mix, _, marks = tema_de_prueba.build()
        sf.write(tmp / "tema.wav", mix, tema_de_prueba.SR)
        runner = web.AppRunner(make_app(tmp / "datos"))
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", 8799).start()
        socks = sim_wled.abrir([14048, 14049])
        try:
            async with ClientSession() as s:
                form = FormData()
                form.add_field("stems", "0")
                form.add_field("file", open(tmp / "tema.wav", "rb"), filename="tema.wav")
                job = (await (await s.post(BASE + "/api/upload", data=form)).json())["job"]
                while not (st := await (await s.get(f"{BASE}/api/jobs/{job}")).json())["listo"]:
                    await asyncio.sleep(0.5)
                assert "id" in st, st
                state = await (await s.get(BASE + "/api/state")).json()
                cfg = state["config"]
                for d, port in zip(cfg["devices"], (14048, 14049)):
                    d.update(ip="127.0.0.1", puerto_ddp=port)
                await s.post(BASE + "/api/config", json=cfg)
                song = await (await s.get(f"{BASE}/api/songs/{st['id']}")).json()
                drop = next(x["start"] for x in song["sections"] if x["type"] == "drop")
                real = [t for n, t in marks if n == "drop"][0]
                print(f"tempo {song['tempo']} (real 140), primer drop {drop:.2f}s (real {real}s)")
                assert abs(song["tempo"] - 140) < 1 and abs(drop - real) < 0.6
                async with s.ws_connect(BASE + "/ws") as ws:
                    await ws.send_json({"t": drop + 1, "playing": True})
                    got = await asyncio.to_thread(sim_wled.leer, socks, 2.0)
                    await ws.send_json({"t": drop + 3, "playing": False})
                for port, leds in ((14048, 91), (14049, 47)):
                    frames = got[port]
                    gaps = np.diff([f[0] for f in frames]) * 1000
                    print(f"tira de {leds}: {len(frames) / 2:.0f} cuadros/s, "
                          f"intervalo p95 {np.percentile(gaps, 95):.1f} ms")
                    assert len(frames) > 70 and all(len(f[1]) == leds * 3 for f in frames)
                    assert any(max(f[1]) > 100 for f in frames)
                r = await s.post(BASE + "/api/youtube", json={"url": "https://example.com/x"})
                job = (await r.json())["job"]
                await asyncio.sleep(0.5)
                assert "error" in await (await s.get(f"{BASE}/api/jobs/{job}")).json()
                r = await s.get(BASE + "/api/state", headers={"Origin": "http://otra.pagina"})
                assert r.status == 403
            print("OK")
        finally:
            await runner.cleanup()


asyncio.run(main())
