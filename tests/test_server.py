import asyncio
import json
import socket
import tempfile
import unittest
from pathlib import Path
from urllib.request import urlopen

import uvicorn
import websockets

from server import broadcast_clients, create_app
from state import MatchState, OVERLAY_KEYS


class OverlayServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "index.html").write_text("<html>overlay</html>", encoding="utf-8")
        self.state = MatchState(self.root / "match.json")
        self.app = create_app(self.state, self.root)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            self.port = listener.getsockname()[1]
        self.server = uvicorn.Server(
            uvicorn.Config(
                self.app,
                host="127.0.0.1",
                port=self.port,
                log_level="critical",
                access_log=False,
            )
        )
        self.server_task = asyncio.create_task(self.server.serve())
        for _ in range(100):
            if self.server.started:
                break
            if self.server_task.done():
                await self.server_task
            await asyncio.sleep(0.02)
        self.assertTrue(self.server.started, "Uvicorn did not start")

    async def asyncTearDown(self):
        self.server.should_exit = True
        await asyncio.wait_for(self.server_task, timeout=5)
        self.temp_dir.cleanup()

    async def test_overlay_endpoint_serves_the_existing_bundle_entry(self):
        def read_overlay():
            with urlopen(f"http://127.0.0.1:{self.port}/overlay", timeout=2) as response:
                return response.status, response.read().decode("utf-8")

        status, content = await asyncio.to_thread(read_overlay)

        self.assertEqual(status, 200)
        self.assertEqual(content, "<html>overlay</html>")

    async def test_websocket_sends_full_snapshot_and_receives_updates(self):
        address = f"ws://127.0.0.1:{self.port}/ws"
        async with websockets.connect(address) as websocket:
            initial = json.loads(await websocket.recv())
            self.assertEqual(tuple(initial), OVERLAY_KEYS)
            self.assertEqual(initial["balls1"], 0)

            self.state.update(balls1=4)
            await broadcast_clients(self.app, self.state.overlay_payload())
            update = json.loads(await websocket.recv())

        self.assertEqual(update["balls1"], 4)
        self.assertEqual(tuple(update), OVERLAY_KEYS)


if __name__ == "__main__":
    unittest.main()
