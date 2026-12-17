import os
import tempfile

import pytest

os.environ["JODGATI_DATA"] = tempfile.mkdtemp(prefix="jodgati-test-")
os.environ["DATABASE_URL"] = "sqlite:///" + os.environ["JODGATI_DATA"] + "/tests.db"
os.environ["JODGATI_TEST_DATABASE"] = os.environ["DATABASE_URL"]
os.environ["GOOGLE_MAPS_API_KEY"] = ""
os.environ["APP_ORIGIN"] = ""
os.environ.setdefault("JODGATI_FIXTURES_ONLY", "1")



@pytest.fixture(autouse=True)
def independent_demo_limits(monkeypatch):
    from collections import defaultdict, deque

    from jodgati.core import flow

    monkeypatch.setattr(flow, "_recent", defaultdict(deque))

@pytest.fixture
def legacy_client_access(monkeypatch):
    """Only historical simulator regression tests run with the operator role."""
    from jodgati.api import access
    from jodgati.core.models import init_db

    init_db(drop=True)

    monkeypatch.setattr(access, "authorize", lambda request: None)
