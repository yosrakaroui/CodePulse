from django.contrib.auth.hashers import Argon2PasswordHasher

from accounts.models import User
from config.settings import base as base_settings


def test_argon2_is_default_hasher_in_non_test_settings():
    assert base_settings.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"


def test_argon2_hasher_is_operational():
    hasher = Argon2PasswordHasher()
    encoded = hasher.encode("Correct-Horse-Battery-9", hasher.salt())

    assert encoded.startswith("argon2$")
    assert hasher.verify("Correct-Horse-Battery-9", encoded)
    assert not hasher.verify("wrong-password", encoded)


def test_user_email_is_stored_lowercase(db):
    user = User.objects.create_user(email="MiXeD@Example.COM", password="Correct-Horse-Battery-9")

    assert user.email == "mixed@example.com"
    assert User.objects.filter(email="mixed@example.com").exists()
