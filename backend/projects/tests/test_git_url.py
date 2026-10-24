import socket

import pytest

from projects.services.exceptions import ImportRejected
from projects.services.git_url import (
    ensure_public_git_host,
    repository_name,
    validate_git_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/owner/repo.git",
        "git://github.com/owner/repo.git",
        "ssh://git@github.com/owner/repo.git",
        "ftp://github.com/owner/repo.git",
        "file:///tmp/repo.git",
        "https://user:pass@github.com/owner/repo.git",
        "https://user@github.com/owner/repo.git",
        "https://github.com:22/owner/repo.git",
        "https://github.com:8443/owner/repo.git",
        "https://127.0.0.1/owner/repo.git",
        "https://10.0.0.1/owner/repo.git",
        "https://192.168.1.10/owner/repo.git",
        "https://169.254.169.254/owner/repo.git",
        "https://0.0.0.0/owner/repo.git",
        "https://[::1]/owner/repo.git",
        "https://[fc00::1]/owner/repo.git",
        "https://[::ffff:127.0.0.1]/owner/repo.git",
        "https://localhost/owner/repo.git",
        "https://foo.localhost/owner/repo.git",
        "https://foo.local/owner/repo.git",
        "https://foo.internal/owner/repo.git",
        "https://github/owner/repo.git",
        "https://github.com",
        "https://github.com/",
        "https://github.com/owner/repo.git?ref=main",
        "https://github.com/owner/repo.git#fragment",
        "https://github.com/owner/repo name.git",
        "https://github.com/owner/repo.git\x00",
        "",
        "   ",
        "https://" + "a" * 2050 + "/repo.git",
    ],
)
def test_rejects_unsafe_or_unsupported_urls(url):
    with pytest.raises(ImportRejected):
        validate_git_url(url)


def test_accepts_and_normalizes_public_https_url():
    assert (
        validate_git_url("HTTPS://GitHub.COM/Owner/Repo.git") == "https://github.com/Owner/Repo.git"
    )
    assert (
        validate_git_url("https://github.com:443/owner/repo.git")
        == "https://github.com/owner/repo.git"
    )
    assert (
        validate_git_url("https://github.com./owner/repo.git")
        == "https://github.com/owner/repo.git"
    )


def test_accepts_public_ipv6_literal():
    assert (
        validate_git_url("https://[2606:4700:4700::1111]/owner/repo.git")
        == "https://[2606:4700:4700::1111]/owner/repo.git"
    )


def test_repository_name():
    assert repository_name("https://github.com/org/my-repo.git") == "my-repo"
    assert repository_name("https://github.com/org/my-repo.git/") == "my-repo"
    assert repository_name("https://github.com/org/repo") == "repo"
    assert repository_name("https://github.com/") == "Dépôt Git"


def _addrinfo(*addresses):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)) for address in addresses]


def test_dns_rejects_private_resolution(monkeypatch):
    monkeypatch.setattr(
        "projects.services.git_url.socket.getaddrinfo",
        lambda *args, **kwargs: _addrinfo("127.0.0.1"),
    )
    with pytest.raises(ImportRejected, match="non publique"):
        ensure_public_git_host("https://example.com/owner/repo.git")


def test_dns_rejects_mixed_public_and_private(monkeypatch):
    monkeypatch.setattr(
        "projects.services.git_url.socket.getaddrinfo",
        lambda *args, **kwargs: _addrinfo("1.1.1.1", "10.0.0.5"),
    )
    with pytest.raises(ImportRejected, match="non publique"):
        ensure_public_git_host("https://example.com/owner/repo.git")


def test_dns_accepts_public_addresses(monkeypatch):
    monkeypatch.setattr(
        "projects.services.git_url.socket.getaddrinfo",
        lambda *args, **kwargs: _addrinfo("1.1.1.1", "8.8.8.8"),
    )
    assert ensure_public_git_host("https://example.com/owner/repo.git") == {"1.1.1.1", "8.8.8.8"}


def test_dns_failure_is_rejected(monkeypatch):
    def fail(*args, **kwargs):
        raise socket.gaierror("inconnu")

    monkeypatch.setattr("projects.services.git_url.socket.getaddrinfo", fail)
    with pytest.raises(ImportRejected, match="introuvable"):
        ensure_public_git_host("https://example.com/owner/repo.git")


def test_dns_timeout_is_rejected(monkeypatch, settings):
    settings.GIT_DNS_TIMEOUT_SECONDS = 0
    monkeypatch.setattr(
        "projects.services.git_url.socket.getaddrinfo",
        lambda *args, **kwargs: (time_sleep(0.1), _addrinfo("1.1.1.1"))[1],
    )
    with pytest.raises(ImportRejected, match="expiré"):
        ensure_public_git_host("https://example.com/owner/repo.git")


def time_sleep(seconds: float) -> None:
    import time

    time.sleep(seconds)
