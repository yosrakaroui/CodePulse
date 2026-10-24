import pytest

from common.masking import mask_known_values, mask_secrets


@pytest.mark.parametrize(
    ("raw", "forbidden"),
    [
        ("password=hunter2", "hunter2"),
        ("db_password: 'very-secret'", "very-secret"),
        ('api_key="abc123456789"', "abc123456789"),
        ("Authorization: Bearer abcdef123456789", "abcdef123456789"),
        ("token: eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature123", "eyJhbGci"),
        ("url https://alice:pa55word@example.com/repo", "pa55word"),
        ("key AKIAABCDEFGHIJKLMNOP", "AKIAABCDEFGHIJKLMNOP"),
        ("token ghp_abcdefghijklmnopqrstuvwxyz123456", "ghp_abcdefghijklmnopqrstuvwxyz123456"),
    ],
)
def test_secrets_are_masked(raw, forbidden):
    masked = mask_secrets(raw)

    assert forbidden not in masked
    assert "***" in masked or "MASQUEE" in masked


def test_non_secret_text_is_preserved():
    text = "Le token_count vaut 42 et le fichier est src/app.py."

    assert mask_secrets(text) == text


def test_private_key_block_is_removed():
    raw = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEowIBAAKCAQEAsecret\n"
        "-----END RSA PRIVATE KEY-----"
    )

    masked = mask_secrets(raw)

    assert "MIIEowIBAAKCAQEAsecret" not in masked
    assert "CLE PRIVEE MASQUEE" in masked


def test_known_secret_values_are_masked():
    raw = "connexion avec la valeur valeur-secrete-tres-longue et short"

    masked = mask_known_values(raw, ["valeur-secrete-tres-longue", "short"])

    assert "valeur-secrete-tres-longue" not in masked
    assert "short" in masked


def test_empty_input_is_safe():
    assert mask_secrets("") == ""
    assert mask_secrets(None) == ""
