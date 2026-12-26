"""Short-lived local HTTP server for integration tests and transport benchmarks."""

import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Thread

import uvicorn

from incidentpilot.api.routes import create_app


@contextmanager
def loopback() -> Iterator[str]:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(),
                proxy_headers=False,
                http="h11",
                access_log=False,
                ws="none",
                log_config=None,
                server_header=False,
                limit_concurrency=32,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started and time.monotonic() < deadline and thread.is_alive():
                time.sleep(0.01)
            if not server.started:
                raise RuntimeError("local listener failed to start")
            yield origin
        finally:
            server.should_exit = True
            thread.join(5)
            if thread.is_alive():
                raise RuntimeError("local listener failed to stop")
