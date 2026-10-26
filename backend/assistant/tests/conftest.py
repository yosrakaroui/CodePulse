import pytest

from assistant.tests.helpers import OpenAIStub


@pytest.fixture
def assistant_stub():
    stub = OpenAIStub()
    try:
        yield stub
    finally:
        stub.close()
