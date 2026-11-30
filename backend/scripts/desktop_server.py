"""Loopback server launched by the desktop application."""

import argparse
import asyncio
import os
import socket
import sys
import threading
from pathlib import Path

import uvicorn
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response
from starlette.staticfiles import StaticFiles


async def serve(data_dir: Path) -> None:
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.environ.update(
        TISO_SETTINGS_FILE=str(data_dir / "amap.json"),
        TISO_RESULTS_FILE=str(data_dir / "queries.sqlite3"),
        TISO_METRO_DIR=str(data_dir / "metro"),
    )

    from app.main import app

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

        @app.middleware("http")
        async def check_origin(request, call_next):
            if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("origin") != origin:
                return Response(status_code=403)
            return await call_next(request)

        frontend = Path(__file__).resolve().parent / "web"
        app.mount("/", StaticFiles(directory=frontend, html=True), name="desktop")

        server = uvicorn.Server(uvicorn.Config(
            app, lifespan="on", http="h11", ws="none",
            log_level="critical", access_log=False, timeout_graceful_shutdown=3,
        ))
        loop = asyncio.get_running_loop()

        def stop_on_parent_exit() -> None:
            # The desktop process owns the write end of this pipe.
            sys.stdin.buffer.read()
            try:
                loop.call_soon_threadsafe(setattr, server, "should_exit", True)
            except RuntimeError:
                pass  # The event loop already shut down.

        threading.Thread(target=stop_on_parent_exit, daemon=True).start()
        task = asyncio.create_task(server.serve(sockets=[listener]))
        while not server.started and not task.done():
            await asyncio.sleep(0.02)
        if not server.started:
            await task
            raise SystemExit(1)
        print(port, flush=True)
        await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data_dir", type=Path)
    asyncio.run(serve(parser.parse_args().data_dir))
