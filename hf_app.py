"""Hugging Face Spaces entrypoint serving the 14-page NAV Research Flask app on port 7860."""

from __future__ import annotations

import os
from a2wsgi import WSGIMiddleware
from fastapi import FastAPI
import uvicorn

from app import app as flask_app

asgi_app = FastAPI(title="NAV Research")
asgi_app.mount("/", WSGIMiddleware(flask_app))

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    uvicorn.run(asgi_app, host="0.0.0.0", port=port)

