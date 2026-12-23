"""Compresión gzip de lo que es texto (HTML, CSS, JS, fuentes TTF…): Caddy no comprime con la orden de una línea.

No toca el audio ni las descargas (perderían los saltos por rangos) ni la API (respuestas con datos de la
cuenta), salvo el catálogo de Mixlight, que es público y grande.
"""

from __future__ import annotations

import gzip

TYPES = ("text/html", "text/css", "text/javascript", "text/plain", "application/json", "application/xml",
         "image/svg+xml", "font/ttf")
MIN_SIZE = 1024
PUBLIC_API = ("/mixlight/api/catalog",)


class TextGzip:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or path.startswith(("/storage/", "/descargas/")) \
                or ("/api/" in path and not path.endswith(PUBLIC_API)):
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        accepts = b"gzip" in headers.get(b"accept-encoding", b"") and b"range" not in headers
        start: dict | None = None
        chunks: list[bytes] = []

        async def out(message):
            nonlocal start
            if message["type"] == "http.response.start":
                h = {k.lower(): v for k, v in message["headers"]}
                ctype = h.get(b"content-type", b"").decode("latin-1").split(";")[0].strip()
                if message["status"] == 200 and ctype in TYPES and b"content-encoding" not in h:
                    start = message         # se guarda hasta tener el cuerpo entero (páginas y scripts: poco)
                    return
                return await send(message)
            if start is None:
                return await send(message)
            chunks.append(message.get("body", b""))
            if message.get("more_body"):
                return
            body = b"".join(chunks)
            extra = [(b"vary", b"Accept-Encoding")]
            if accepts and len(body) >= MIN_SIZE:
                body = gzip.compress(body, 6, mtime=0)
                extra += [(b"content-encoding", b"gzip"), (b"content-length", str(len(body)).encode())]
                start["headers"] = [(k, v) for k, v in start["headers"] if k.lower() != b"content-length"]
            start["headers"] = [*start["headers"], *extra]
            await send(start)
            await send({"type": "http.response.body", "body": body})

        await self.app(scope, receive, out)
