import pytest
from rest_framework.test import APIClient

from accounts.models import User

TEST_PASSWORD = "Correct-Horse-Battery-9"


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="alice@example.com",
        password=TEST_PASSWORD,
        display_name="Alice",
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        email="bob@example.com",
        password=TEST_PASSWORD,
        display_name="Bob",
    )


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auth_client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client
