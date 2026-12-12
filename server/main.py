"""Clue-Less server subsystem.

Serves the browser client over HTTP and accepts WebSocket connections at /ws,
all on one port. Every message in and out is written to the system log -- keep
it visible in the demo video to show the client/server traffic.

Run:  .venv/bin/python server/main.py   then open http://localhost:8765
"""

import asyncio
import logging
import mimetypes
from http import HTTPStatus
from pathlib import Path
from urllib.parse import unquote

from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.http11 import Response

from hub import Hub

HOST = "0.0.0.0"
PORT = 8765
CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"

log = logging.getLogger("clueless")


def _plain_response(status, text):
    body = text.encode()
    headers = Headers([("Content-Type", "text/plain; charset=utf-8"),
                       ("Content-Length", str(len(body)))])
    return Response(status.value, status.phrase, headers, body)


def serve_static(connection, request):
    """Serve the client files over plain HTTP; let /ws continue to the WebSocket handshake.

    Only files inside client/ are served: anything that resolves outside it
    (e.g. /../server/hub.py) or does not exist gets a 404.
    """
    if request.path == "/ws":
        return None
    path = unquote(request.path.split("?", 1)[0])
    if path == "/":
        path = "/index.html"

    try:
        filename = (CLIENT_DIR / path.lstrip("/")).resolve()
        found = filename.is_relative_to(CLIENT_DIR) and filename.is_file()
    except (OSError, ValueError):  # e.g. a NUL byte or over-long name in the path
        found = False
    if not found:
        return _plain_response(HTTPStatus.NOT_FOUND, "Not found")

    content_type, _ = mimetypes.guess_type(filename)
    body = filename.read_bytes()
    headers = Headers([("Content-Type", content_type or "application/octet-stream"),
                       ("Content-Length", str(len(body)))])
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
