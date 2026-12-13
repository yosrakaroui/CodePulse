from unittest.mock import Mock, patch

import pytest
from django.test import override_settings

from projects.services.exceptions import ImportRejected
from projects.services.github_import import download_github_archive, parse_github_url, validate_ref


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://github.com/octo-cat/sample",
            ("octo-cat", "sample", "https://github.com/octo-cat/sample"),
        ),
        (
            "https://github.com/octo-cat/sample.git",
            ("octo-cat", "sample", "https://github.com/octo-cat/sample"),
        ),
    ],
)
def test_parse_github_url_accepts_only_canonical_repo_urls(url, expected):
    assert parse_github_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/o/r",
        "https://github.com.evil.test/o/r",
        "https://attacker@github.com/o/r",
        "https://github.com/o/r/tree/main",
        "https://github.com/o/r?x=1",
        "https://github.com/o/r#main",
        "file://github.com/o/r",
        "ssh://git@github.com/o/r",
        "https://github.com/%2e%2e/repo",
    ],
)
def test_parse_github_url_rejects_abuse(url):
    with pytest.raises(ImportRejected):
        parse_github_url(url)


@pytest.mark.parametrize("ref", ["main", "release/2026.1", "feature-x"])
def test_branch_names_allow_simple_git_refs(ref):
    assert validate_ref(ref) == ref


@pytest.mark.parametrize("ref", ["../secret", "a//b", ".hidden", "main.lock", "bad branch", "x/"])
def test_branch_names_reject_git_revision_abuse(ref):
    with pytest.raises(ImportRejected):
        validate_ref(ref)


@override_settings(GITHUB_IMPORT_TIMEOUT_SECONDS=3, GITHUB_ARCHIVE_MAX_BYTES=4)
def test_github_archive_has_bounded_size_and_timeout():
    response = Mock(status_code=200)
    response.iter_content.return_value = [b"123", b"45"]
    with patch("projects.services.github_import.requests.get", return_value=response) as get:
        with pytest.raises(ImportRejected, match="taille maximale"):
            download_github_archive("owner", "repo", "main")
    assert get.call_args.kwargs["allow_redirects"] is False
    assert get.call_args.kwargs["timeout"] == 3


def test_github_archive_rejects_redirect_to_untrusted_host():
    response = Mock(status_code=302, headers={"Location": "https://evil.example/archive.zip"})
    with patch("projects.services.github_import.requests.get", return_value=response) as get:
        with pytest.raises(ImportRejected, match="hôte non autorisé"):
            download_github_archive("owner", "repo", "main")
    get.assert_called_once()


def test_private_repository_without_token_returns_safe_not_found_message():
    response = Mock(status_code=404)
    with patch("projects.services.github_import.requests.get", return_value=response):
        with pytest.raises(ImportRejected, match="accès privé non autorisé"):
            download_github_archive("owner", "private-repo", "main")


@pytest.mark.django_db
def test_repository_list_reports_missing_private_encryption_configuration(api_client, user):
    from rest_framework_simplejwt.tokens import AccessToken

    access = str(AccessToken.for_user(user))
    with override_settings(GITHUB_TOKEN_ENCRYPTION_KEY=""):
        response = api_client.get(
            "/api/projects/github/repositories/",
            HTTP_AUTHORIZATION=f"Bearer {access}",
        )
    assert response.status_code == 200
    assert response.json()["private_access_configured"] is False
