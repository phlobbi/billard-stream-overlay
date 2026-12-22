"""Local FastAPI server and its dedicated Uvicorn worker thread."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PySide6.QtCore import QThread, Signal

from state import MatchState


HOST = "127.0.0.1"
PORT = 8765


def _web_root() -> Path:
    if getattr(sys, "frozen", False):
        root = Path(sys._MEIPASS)  # type: ignore[attr-defined]
        return root / "web"
    return Path(__file__).resolve().parent / "dist"


def create_app(state: MatchState, web_root: Path | str | None = None) -> FastAPI:
    root = Path(web_root) if web_root is not None else _web_root()
    clients: set[WebSocket] = set()
    app = FastAPI(title="Pyramid Scoreboard")
    app.state.scoreboard_clients = clients

    @app.get("/state")
    async def get_state() -> dict[str, Any]:
        return state.overlay_payload()

    @app.get("/overlay")
    async def get_overlay() -> FileResponse:
        index_file = root / "index.html"
        if not index_file.is_file():
            raise HTTPException(
                status_code=503,
                detail="Overlay build is missing. Run the frontend build before starting the app.",
            )
        return FileResponse(index_file)

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        await websocket.accept()
        clients.add(websocket)
        try:
            await websocket.send_json(state.overlay_payload())
            while True:
                await websocket.receive()
        except WebSocketDisconnect:
            pass
        finally:
            clients.discard(websocket)

    assets = root / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    return app


async def broadcast_clients(app: FastAPI, payload: dict[str, Any]) -> None:
    clients: set[WebSocket] = app.state.scoreboard_clients
    for client in tuple(clients):
        try:
            await client.send_json(payload)
        except (RuntimeError, WebSocketDisconnect):
            clients.discard(client)


class OverlayServerThread(QThread):
    """Runs Uvicorn on a worker thread without blocking the Qt event loop."""

    listening = Signal(str)
    startup_failed = Signal(str)
    server_error = Signal(str)
    stopped = Signal()

    def __init__(self, state: MatchState, parent: Any = None):
        super().__init__(parent)
        self.state = state
        self.app = create_app(state)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._uvicorn: uvicorn.Server | None = None
        self._ready = False
        self._stop_requested = False

    def run(self) -> None:
        try:
            asyncio.run(self._serve())
        except Exception as error:
            message = f"Локальный сервер остановлен с ошибкой: {error}"
            if not self._stop_requested:
                if self._ready:
                    self.server_error.emit(message)
                else:
                    self.startup_failed.emit(message)
        finally:
            self._loop = None
            self._uvicorn = None
            self.stopped.emit()

    async def _serve(self) -> None:
        self._loop = asyncio.get_running_loop()
        config = uvicorn.Config(
            self.app,
            host=HOST,
            port=PORT,
            log_level="warning",
            log_config=None,
            access_log=False,
        )
        self._uvicorn = uvicorn.Server(config)
        if self._stop_requested:
            self._uvicorn.should_exit = True
        server_task = asyncio.create_task(self._uvicorn.serve())

        while not self._uvicorn.started and not server_task.done():
            await asyncio.sleep(0.05)

        if not self._uvicorn.started:
            await server_task
            raise RuntimeError(f"Uvicorn did not start on http://{HOST}:{PORT}")

        self._ready = True
        self.listening.emit(f"http://{HOST}:{PORT}")
        await server_task

    def broadcast(self, payload: dict[str, Any] | None = None) -> None:
        loop = self._loop
        if loop is None or not loop.is_running():
            return
        message = dict(payload) if payload is not None else self.state.overlay_payload()
        try:
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(self._broadcast(message))
            )
        except RuntimeError as error:
            self.server_error.emit(f"Не удалось передать обновление OBS: {error}")

    async def _broadcast(self, payload: dict[str, Any]) -> None:
        await broadcast_clients(self.app, payload)

    def stop(self) -> None:
        self._stop_requested = True
        loop = self._loop
        server = self._uvicorn
        if loop is not None and server is not None and loop.is_running():
            try:
                loop.call_soon_threadsafe(setattr, server, "should_exit", True)
            except RuntimeError as error:
                self.server_error.emit(f"Не удалось остановить сервер: {error}")
        if self.isRunning():
            self.wait()
