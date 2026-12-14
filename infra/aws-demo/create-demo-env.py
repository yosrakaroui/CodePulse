#!/usr/bin/env python3
"""Create the HTTP-only demo .env on the EC2 host without printing secrets."""

from __future__ import annotations

import ipaddress
import secrets
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: create-demo-env.py ELASTIC_IPV4")
        return 2

    try:
        host = str(ipaddress.IPv4Address(sys.argv[1]))
    except ipaddress.AddressValueError:
        print("Expected the Elastic IPv4 address.")
        return 2

    root = Path(__file__).resolve().parents[2]
    example = root / ".env.example"
    target = root / ".env"
    if target.exists():
        print("Refusing to overwrite an existing .env file.")
        return 1
    if not example.is_file():
        print("Missing .env.example at the project root.")
        return 1

    values = {
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(64),
        "DJANGO_DEBUG": "false",
        "DJANGO_ALLOWED_HOSTS": f"{host},localhost,127.0.0.1,backend",
        "DJANGO_CSRF_TRUSTED_ORIGINS": f"http://{host}",
        "DJANGO_SECURE_SSL_REDIRECT": "false",
        "DJANGO_HSTS_SECONDS": "0",
        "DJANGO_SESSION_COOKIE_SECURE": "false",
        "DJANGO_CSRF_COOKIE_SECURE": "false",
        "ENABLE_API_DOCS": "false",
        "POSTGRES_PASSWORD": secrets.token_urlsafe(32),
        "CORS_ALLOWED_ORIGINS": f"http://{host}",
        "VITE_API_URL": f"http://{host}/api",
        "SANDBOX_ENABLED": "false",
    }

    lines = example.read_text(encoding="utf-8").splitlines()
    emitted: set[str] = set()
    result: list[str] = []
    for line in lines:
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            result.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in values:
            result.append(f"{key}={values[key]}")
            emitted.add(key)
        else:
            result.append(line)

    for key, value in values.items():
        if key not in emitted:
            result.append(f"{key}={value}")

    target.write_text("\n".join(result) + "\n", encoding="utf-8")
    target.chmod(0o600)
    print("Production demo .env created with generated secrets; values were not displayed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
