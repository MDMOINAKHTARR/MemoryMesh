"""CLI utility to initialize the SQLite database and seed default registries."""

from __future__ import annotations

from app.config import get_settings
from app.store.db import Database
from app.store.repositories import Store


def main() -> None:
    """Create all tables and seed default predicates and source type priors."""
    settings = get_settings()
    store = Store(Database(settings.db_path))
    store.initialize()
    predicates = store.predicates.list_all()
    priors = store.sources.list_priors()
    print(f"Database initialized at: {settings.db_path}")
    print(f"Tables: {', '.join(store.db.list_tables())}")
    print(f"Seeded {len(predicates)} predicates and {len(priors)} source type priors.")


if __name__ == "__main__":
    main()
