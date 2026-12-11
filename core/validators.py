import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from .constants import PHONE_SUBSCRIBER_LENGTH


def validate_github(value):
    URLValidator(schemes=["http", "https"])(value)
    try:
        url = urlsplit(value)
        valid = url.hostname == "github.com" and not (
            url.username or url.password or url.port is not None
        )
    except ValueError as error:
        raise ValidationError("Укажите ссылку на github.com.") from error
    if not valid:
        raise ValidationError("Укажите ссылку на github.com.")


def normalize_phone(value):
    if not value:
        return None
    if not re.fullmatch(rf"(?:8|\+7)[0-9]{{{PHONE_SUBSCRIBER_LENGTH}}}", value):
        raise ValidationError("Введите номер в формате 8XXXXXXXXXX или +7XXXXXXXXXX.")
    return "+7" + value[-PHONE_SUBSCRIBER_LENGTH:]
