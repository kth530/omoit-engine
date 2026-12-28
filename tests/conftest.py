"""테스트가 같이 쓰는 샘플 표."""

import pytest

from engine.load import load


@pytest.fixture(scope="session")
def tables():
    """sample_data를 읽은 표."""
    return load()
