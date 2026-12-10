import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator


def validate_github(value):
    URLValidator(schemes=["http", "https"])(value)
    url = urlsplit(value)
    if url.hostname != "github.com" or url.username or url.password or url.port:
        raise ValidationError("Укажите ссылку на github.com.")


def normalize_phone(value):
    if not value:
        return None
    if not re.fullmatch(r"(?:8|\+7)[0-9]{10}", value):
        raise ValidationError("Введите номер в формате 8XXXXXXXXXX или +7XXXXXXXXXX.")
    return "+7" + value[-10:]
