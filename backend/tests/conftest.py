"""Shared pytest fixtures providing isolated local_data directories and WAL SQLite test DBs."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import Base, create_app_engine, get_db
from app.main import create_app


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    local_dir = tmp_path / "local_data"
    db_path = local_dir / "student_os_test.db"
    agno_path = local_dir / "agno_sessions_test.db"

    monkeypatch.setenv("LOCAL_DATA_DIR", str(local_dir))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("AGNO_DB_PATH", str(agno_path))
    get_settings.cache_clear()
    settings = get_settings()
    settings.ensure_local_dirs()
    return local_dir


@pytest.fixture()
def db_session(isolated_env: Path) -> Generator[Session, None, None]:
    settings = get_settings()
    test_engine = create_app_engine(settings.database_url)
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        test_engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
