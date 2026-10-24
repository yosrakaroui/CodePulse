from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

from django.conf import settings

from testing.services.exceptions import UnsupportedFramework

IMAGE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,199}$")


@dataclass(frozen=True, slots=True)
class FrameworkSpec:
    name: str
    label: str
    language: str
    image_setting: str
    command: tuple[str, ...]

    @property
    def image(self) -> str:
        value = getattr(settings, self.image_setting)
        if not isinstance(value, str) or not IMAGE_NAME_RE.fullmatch(value):
            raise UnsupportedFramework(
                "L'image de sandbox configurée est invalide.",
                code="sandbox_misconfigured",
            )
        return value

    @property
    def display_command(self) -> str:
        return shlex.join(self.command)


FRAMEWORKS: dict[str, FrameworkSpec] = {
    "pytest": FrameworkSpec(
        name="pytest",
        label="pytest",
        language="python",
        image_setting="SANDBOX_PYTHON_IMAGE",
        command=(
            "python",
            "-m",
            "pytest",
            "-q",
            "--color=no",
            "--tb=short",
            "--capture=tee-sys",
            "-p",
            "no:cacheprovider",
        ),
    ),
    "jest": FrameworkSpec(
        name="jest",
        label="Jest",
        language="javascript",
        image_setting="SANDBOX_NODE_IMAGE",
        command=(
            "jest",
            "--ci",
            "--runInBand",
            "--colors=false",
            "--testTimeout=30000",
        ),
    ),
    "vitest": FrameworkSpec(
        name="vitest",
        label="Vitest",
        language="javascript",
        image_setting="SANDBOX_NODE_IMAGE",
        command=(
            "vitest",
            "run",
            "--globals",
            "--no-color",
            "--reporter=default",
            "--testTimeout=30000",
        ),
    ),
}

DEFAULT_ORDER = ("pytest", "jest", "vitest")


def spec_for(framework: str) -> FrameworkSpec:
    spec = FRAMEWORKS.get(framework)
    if spec is None:
        raise UnsupportedFramework(
            "Ce framework de test n'est pas pris en charge.",
            code="test_framework_unavailable",
        )
    return spec


def supported_frameworks() -> tuple[str, ...]:
    return DEFAULT_ORDER
