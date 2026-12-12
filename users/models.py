from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.db.models.functions import Lower, Right
from django.utils import timezone

from core.constants import (
    PHONE_MAX_LENGTH,
    PHONE_SUBSCRIBER_LENGTH,
    USER_ABOUT_MAX_LENGTH,
    USER_NAME_MAX_LENGTH,
)
from core.validators import normalize_phone, validate_github

from .managers import UserManager
from .utils import generate_avatar


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField("Email", unique=True)
    name = models.CharField("Имя", max_length=USER_NAME_MAX_LENGTH)
    surname = models.CharField("Фамилия", max_length=USER_NAME_MAX_LENGTH)
    avatar = models.ImageField("Аватар", upload_to="avatars/")
    phone = models.CharField(
        "Телефон",
        max_length=PHONE_MAX_LENGTH,
        unique=True,
        null=True,
        blank=True,
        validators=[normalize_phone],
    )
    github_url = models.URLField("GitHub", blank=True, validators=[validate_github])
    about = models.TextField("О себе", max_length=USER_ABOUT_MAX_LENGTH, blank=True)
    is_active = models.BooleanField("Активен", default=True)
    is_staff = models.BooleanField("Администратор", default=False)
    date_joined = models.DateTimeField("Дата регистрации", default=timezone.now)
    skills = models.ManyToManyField(
        "core.Skill", related_name="users", blank=True, verbose_name="Навыки"
    )

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "surname"]

    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"
        ordering = ("-date_joined", "-pk")
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="user_email_ci_unique",
                violation_error_message="Этот email уже зарегистрирован.",
            ),
            models.UniqueConstraint(
                Right("phone", PHONE_SUBSCRIBER_LENGTH),
                name="user_phone_subscriber_unique",
                violation_error_message="Этот телефон уже используется.",
            ),
        ]

    def __str__(self):
        return f"{self.name} {self.surname} ({self.email})"

    def get_full_name(self):
        return f"{self.name} {self.surname}".strip()

    def get_short_name(self):
        return self.name

    def clean(self):
        super().clean()
        self.email = self.email.lower()
        self.phone = normalize_phone(self.phone)

    def save(self, *args, **kwargs):
        self.email = self.email.lower()
        self.phone = normalize_phone(self.phone)
        if not self.avatar:
            avatar = generate_avatar(self.email, self.name)
            self.avatar.save(avatar.name, avatar, save=False)
        super().save(*args, **kwargs)
