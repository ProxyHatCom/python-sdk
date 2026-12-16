import pytest
import respx

from proxyhat import AsyncProxyHat, ProxyHat

BASE_URL = "https://api.proxyhat.com/v1"


class SleepRecorder:
    """Stands in for the client's ``_sleep`` so retry tests run instantly and can assert waits."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


class AsyncSleepRecorder(SleepRecorder):
    async def __call__(self, seconds: float) -> None:  # type: ignore[override]
        self.calls.append(seconds)


@pytest.fixture
def sleeps(monkeypatch):
    rec = SleepRecorder()
    monkeypatch.setattr(ProxyHat, "_sleep", staticmethod(rec))
    return rec


@pytest.fixture
def async_sleeps(monkeypatch):
    rec = AsyncSleepRecorder()
    monkeypatch.setattr(AsyncProxyHat, "_sleep", staticmethod(rec))
    return rec


@pytest.fixture
def client(sleeps):
    c = ProxyHat(api_key="ph_test_key", base_url=BASE_URL)
    yield c
    c.close()


@pytest.fixture
async def async_client(async_sleeps):
    c = AsyncProxyHat(api_key="ph_test_key", base_url=BASE_URL)
    yield c
    await c.close()


@pytest.fixture
def mock_api():
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as respx_mock:
        yield respx_mock
