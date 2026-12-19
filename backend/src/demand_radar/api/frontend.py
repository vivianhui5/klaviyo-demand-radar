"""Serve the built frontend from the API, so a deploy is one origin.

One origin means no CORS and a cookie the browser always sends. Client-side
routes (``/products/SKU-1001``) fall back to ``index.html``.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# Vite fingerprints everything under assets/, so it can be cached for good.
IMMUTABLE = "public, max-age=31536000, immutable"


class _ImmutableFiles(StaticFiles):
    async def get_response(self, path, scope):  # type: ignore[no-untyped-def]
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = IMMUTABLE
        return response


def serve_frontend(app: FastAPI, directory: str | Path) -> None:
    """Mount the build at ``/``. Call after every API route is registered."""
    root = Path(directory).resolve()
    index = root / "index.html"
    if not index.is_file():
        raise RuntimeError(f"No frontend build at {root}; run `npm run build` first")
    if (root / "assets").is_dir():
        app.mount("/assets", _ImmutableFiles(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith(("api/", "oauth/")):
            raise HTTPException(404)
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            return FileResponse(file)
        # index.html must revalidate, or a deploy leaves browsers on old asset names.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
