import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def base_temporal(tmp_path, monkeypatch):
    """db_local apuntando a una base SQLite vacía y temporal (nunca toca finanzas.db)."""
    from planificador import db_local
    monkeypatch.setattr(db_local, "DB_PATH", tmp_path / "prueba.db")
    db_local.init_db()
    return db_local
