"""Clue-Less server subsystem.

Serves the browser client over HTTP and accepts WebSocket connections at /ws,
all on one port. Every message in and out is written to the system log -- that
log is what we show in the skeletal demo video.

Run:  .venv/bin/python server/main.py   then open http://localhost:8765
"""

import asyncio
import logging
import mimetypes
from http import HTTPStatus
from pathlib import Path

from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.http11 import Response

from hub import Hub

HOST = "0.0.0.0"
PORT = 8765
CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/client.js": ("client.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}

log = logging.getLogger("clueless")


def serve_static(connection, request):
    """Serve the client files over plain HTTP; let /ws continue to the WebSocket handshake."""
    if request.path == "/ws":
        return None
    entry = STATIC_FILES.get(request.path)
    if entry is None:
        return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")
    filename, content_type = entry
    body = (CLIENT_DIR / filename).read_bytes()
    headers = Headers([("Content-Type", content_type), ("Content-Length", str(len(body)))])
    return Response(HTTPStatus.OK.value, "OK", headers, body)


def serve_static(connection, request):
    if request.path == "/ws":
        return None
    elif request.path == "/":
        path = "/index.html"
    else:
        path = request.path
        
    filename = CLIENT_DIR / path.lstrip("/")
    content_type, _ = mimetypes.guess_type(filename)
    body = filename.read_bytes()

    headers = Headers([("Content-Type", content_type), ("Content-Length", str(len(body)))])
    return Response(HTTPStatus.OK.value, "OK", headers, body)


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s.%(msecs)03d  %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("websockets").setLevel(logging.WARNING)  # keep the demo log to our messages
    hub = Hub()
    async with serve(hub.handle, HOST, PORT, process_request=serve_static) as server:
        log.info("Clue-Less server listening on http://localhost:%d", PORT)
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
