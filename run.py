"""Uvicorn entrypoint: `uvicorn run:app` (04-TECHNICAL-CONSTRAINTS.md).

Reads `IT_DB_PATH` from the environment (default `data/issuetrack.db`) and
exposes the ASGI app object as `app`.
"""

from __future__ import annotations

import os

from app.main import create_app

app = create_app(os.environ.get("IT_DB_PATH", "data/issuetrack.db"))


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
