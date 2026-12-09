# backend/tests/test_db_pool_settings.py
"""DB pool settings: configurable for server databases, skipped for SQLite.
No real connection is made."""
from unittest.mock import patch

from app.core.config import Settings
from app.db import session as session_module
from app.db.session import build_engine_kwargs


def test_pool_defaults():
    s = Settings(_env_file=None)
    assert s.db_pool_size == 5
    assert s.db_max_overflow == 5
    assert s.db_pool_recycle == 1800


def test_server_database_gets_pool_arguments():
    custom = Settings(_env_file=None, db_pool_size=3, db_max_overflow=2, db_pool_recycle=600)
    with patch.object(session_module, "settings", custom):
        kwargs = build_engine_kwargs("postgresql+psycopg://u:p@host:5432/db")
    assert kwargs == {
        "pool_pre_ping": True,
        "pool_size": 3,
        "max_overflow": 2,
        "pool_recycle": 600,
    }


def test_sqlite_gets_only_pre_ping():
    assert build_engine_kwargs("sqlite:///test.db") == {"pool_pre_ping": True}
