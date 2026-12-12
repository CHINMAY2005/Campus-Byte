"""Pytest fixtures for CampusBite API integration tests."""

import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["SEED_DEMO_DATA"] = "false"
os.environ["RATE_LIMIT_REQUESTS"] = "5"
os.environ["RATE_LIMIT_WINDOW_SECONDS"] = "1"

import app.main as app_main  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Restaurant, User, UserRole  # noqa: E402
import app.services.reminders as reminders_service  # noqa: E402


@pytest.fixture()
def test_db_engine(tmp_path):
    db_file = tmp_path / "test_campusbite.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db_session(test_db_engine):
    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_db_engine,
        expire_on_commit=False,
    )
    with TestingSessionLocal() as session:
        yield session


@pytest.fixture()
def client(test_db_engine, monkeypatch):
    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_db_engine,
        expire_on_commit=False,
    )

    monkeypatch.setattr(app_main, "engine", test_db_engine)
    monkeypatch.setattr(app_main, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(reminders_service, "SessionLocal", TestingSessionLocal)

    app = create_app()

    def _override_get_db():
        with TestingSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def reset_rate_limit(client):
    """Reset the in-memory rate limiter bucket between sequential API calls in multi-step tests."""
    def _reset():
        if hasattr(client.app.state, "rate_limiter"):
            client.app.state.rate_limiter.reset()
    return _reset


@pytest.fixture()
def actors(db_session):
    """Create two restaurants, two owners, two customers, two drivers, and one admin."""
    rest_a = Restaurant(name="Spice A", cuisine="Indian", address="Block A", is_open=True)
    rest_b = Restaurant(name="Cafe B", cuisine="Cafe", address="Block B", is_open=True)
    db_session.add_all([rest_a, rest_b])
    db_session.flush()

    pw = hash_password("Secret123!")
    cust1 = User(email="cust1@campus.edu", password_hash=pw, full_name="Cust One", role=UserRole.CUSTOMER)
    cust2 = User(email="cust2@campus.edu", password_hash=pw, full_name="Cust Two", role=UserRole.CUSTOMER)
    owner_a = User(
        email="owner_a@campus.edu",
        password_hash=pw,
        full_name="Owner A",
        role=UserRole.RESTAURANT_OWNER,
        restaurant_id=rest_a.id,
    )
    owner_b = User(
        email="owner_b@campus.edu",
        password_hash=pw,
        full_name="Owner B",
        role=UserRole.RESTAURANT_OWNER,
        restaurant_id=rest_b.id,
    )
    driver1 = User(
        email="driver1@campus.edu",
        password_hash=pw,
        full_name="Driver One",
        role=UserRole.DELIVERY_PARTNER,
    )
    driver2 = User(
        email="driver2@campus.edu",
        password_hash=pw,
        full_name="Driver Two",
        role=UserRole.DELIVERY_PARTNER,
    )
    admin = User(
        email="admin@campus.edu",
        password_hash=pw,
        full_name="Admin User",
        role=UserRole.ADMIN,
    )
    db_session.add_all([cust1, cust2, owner_a, owner_b, driver1, driver2, admin])
    db_session.flush()

    rest_a.owner_id = owner_a.id
    rest_b.owner_id = owner_b.id
    db_session.commit()

    def _tok(user):
        return create_access_token(
            user_id=str(user.id),
            email=user.email,
            role=user.role.value,
            token_version=user.token_version,
        )

    return {
        "rest_a": rest_a,
        "rest_b": rest_b,
        "cust1": cust1,
        "cust2": cust2,
        "owner_a": owner_a,
        "owner_b": owner_b,
        "driver1": driver1,
        "driver2": driver2,
        "admin": admin,
        "tokens": {
            "cust1": _tok(cust1),
            "cust2": _tok(cust2),
            "owner_a": _tok(owner_a),
            "owner_b": _tok(owner_b),
            "driver1": _tok(driver1),
            "driver2": _tok(driver2),
            "admin": _tok(admin),
        },
    }
