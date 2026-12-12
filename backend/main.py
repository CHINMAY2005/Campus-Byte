"""Root ASGI entrypoint alias so `uvicorn main:app` works when rootDir is `backend/`."""

from app.main import app

__all__ = ["app"]
