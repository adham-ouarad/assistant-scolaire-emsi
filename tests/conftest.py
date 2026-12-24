"""Loaded by pytest before every test file: tests never touch the real database or send real emails,
even when a single file is run alone."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["ADMIN_TOKEN"] = "secret"
os.environ["STAFF_EMAIL"] = "admin@ecole.ma"
os.environ["SMTP_HOST"] = ""

# the older tests call the student API without signing in; tests/test_auth.py turns login on itself
os.environ.setdefault("REQUIRE_LOGIN", "false")
os.environ.setdefault("WARM_UP", "false")  # no model loading in the background during tests
os.environ.setdefault("BACKUP_ENABLED", "false")  # no daily backup thread during tests

import pytest


@pytest.fixture(autouse=True)
def fresh_keyword_index():
    # the keyword index is cached in memory; tests use different fake embeddings, so each starts without it
    from app import hybrid
    hybrid._index = None
    yield
    hybrid._index = None


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    # rate-limit counters are kept in memory; every test starts with none
    from app import security
    security.reset()
    yield
