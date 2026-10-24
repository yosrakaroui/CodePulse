from django.db import IntegrityError, transaction

from accounts.models import User


class EmailAlreadyExists(Exception):
    pass


def register_user(*, email: str, password: str, display_name: str = "") -> User:
    normalized_email = email.strip().lower()
    if User.objects.filter(email=normalized_email).exists():
        raise EmailAlreadyExists
    try:
        with transaction.atomic():
            return User.objects.create_user(
                email=normalized_email,
                password=password,
                display_name=display_name.strip(),
            )
    except IntegrityError as exc:
        raise EmailAlreadyExists from exc
