import pytest
from django.core.cache import cache

from integrations.tests.helpers import GitLabStub


@pytest.fixture
def gitlab_stub():
    cache.clear()
    stub = GitLabStub()
    try:
        yield stub
    finally:
        stub.close()
        cache.clear()
