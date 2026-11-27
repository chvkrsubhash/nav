"""Hugging Face Spaces entrypoint serving the 14-page NAV Research Flask app on port 7860."""

from __future__ import annotations

import os
from a2wsgi import WSGIMiddleware
from fastapi import FastAPI
import uvicorn

try:
    import spaces
except ImportError:  # local fallback outside Hugging Face ZeroGPU
    class _DummySpaces:
        @staticmethod
        def GPU(fn=None, **_kwargs):
            return fn if fn is not None else (lambda f: f)
    spaces = _DummySpaces()

from app import app as flask_app


@spaces.GPU
def _hf_zerogpu_keepalive() -> str:
    """Register @spaces.GPU for Hugging Face ZeroGPU Space runtime compatibility."""
    return "NAV Research ready"


asgi_app = FastAPI(title="NAV Research")
asgi_app.mount("/", WSGIMiddleware(flask_app))

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    uvicorn.run(asgi_app, host="0.0.0.0", port=port)
