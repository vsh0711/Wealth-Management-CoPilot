import pytest

from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.domain.dataset import load_dataset


@pytest.fixture(scope="session")
def data():
    return load_dataset()


@pytest.fixture
def sessions():
    # A fresh store each time, because tests revoke sessions.
    return SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS)
