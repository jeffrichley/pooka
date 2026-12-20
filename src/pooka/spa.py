"""Serve the built web app (`web/`, ADR 0010) from the web server.

`just web-build` builds the app into `web_dist/` beside this module. The server answers
a file of the build with that file, and every other path that isn't `/api/*` with
`index.html`, so a deep link works on reload. `/api/*` never falls back: an API path no
route answers is a 404 as JSON.
"""

from pathlib import Path

import structlog
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

WEB_DIST = Path(__file__).parent / "web_dist"
"""Where `just web-build` puts the app, and where the wheel carries it."""

_CSP_BASE = (
    "default-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "script-src 'self'; style-src 'self'; "
)
CSP = _CSP_BASE + "frame-ancestors 'none'"
"""Sent with every HTML response, and with the API's. Block content is untrusted (spec
#56), so nothing the page loads or runs may come from outside Pooka, and nothing may
frame it."""

GALLERY_CSP = _CSP_BASE + "frame-ancestors 'self'"
"""Sent with `/gallery` alone: the gallery previews the app at phone width in a frame of
its own, so Pooka's own pages may frame that one route."""

log = structlog.get_logger()


def mount_app(web: FastAPI, dist: Path = WEB_DIST) -> bool:
    """Serve the built app at `/`, after every route already on `web`.

    Args:
        web: The app to add the catch-all route to. Call this last, so the API's own
            routes match first.
        dist: The build's folder.

    Returns:
        Whether the app is served. With no build in `dist`, it logs an error and
        returns `False`, and `web` keeps serving the API alone.
    """
    index = dist / "index.html"
    if not index.is_file():
        log.error("web.build_missing", dist=str(dist), fix="run `just web-build`")
        return False
    root = dist.resolve()

    @web.get("/{path:path}", include_in_schema=False)
    async def app_file(path: str) -> FileResponse:
        """Answer a file of the build, else the app's page."""
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="no such route")
        file = (root / path).resolve()
        if file.is_file() and file.is_relative_to(root) and file.name != "index.html":
            return FileResponse(file)
        policy = GALLERY_CSP if path.rstrip("/") == "gallery" else CSP
        return FileResponse(index, headers={"Content-Security-Policy": policy})

    return True
