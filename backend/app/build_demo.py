"""Build a disposable example database and warm the container's embedding cache."""

import asyncio
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from httpx import ASGITransport, AsyncClient


async def main() -> None:
    destination = Path(os.environ["DB_PATH"]).resolve()
    if destination.exists():
        raise FileExistsError(f"Example database already exists: {destination}")

    # Seed through the real API, without using a developer's configured provider or database.
    from app.config import Settings
    from app.main import create_app

    with TemporaryDirectory() as cache:
        app = create_app(Settings(db_path=destination, llm_provider="none", cache_dir=Path(cache)))
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://demo") as client:
                response = await client.post("/demo/seed")
                response.raise_for_status()


if __name__ == "__main__":
    asyncio.run(main())
