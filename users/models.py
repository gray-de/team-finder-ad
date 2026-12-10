import hashlib
import uuid
from io import BytesIO

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.files.base import ContentFile
from django.db import models
from django.db.models.functions import Lower, Right
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from core.constants import (
    AVATAR_COLORS,
    AVATAR_FONT_SIZE,
    AVATAR_SIZE,
    PHONE_MAX_LENGTH,
    PHONE_SUBSCRIBER_LENGTH,
    USER_ABOUT_MAX_LENGTH,
    USER_NAME_MAX_LENGTH,
)
from core.validators import normalize_phone, validate_github


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Укажите email.")
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Суперпользователь должен иметь is_staff и is_superuser.")
        return self.create_user(email, password, **extra_fields)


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
    favorites = models.ManyToManyField(
        "projects.Project",
        related_name="interested_users",
        blank=True,
        verbose_name="Избранные проекты",
    )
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
            self.generate_avatar()
        super().save(*args, **kwargs)

    def generate_avatar(self):
        color = AVATAR_COLORS[
            int(hashlib.sha256(self.email.encode()).hexdigest(), 16) % len(AVATAR_COLORS)
        ]
        picture = Image.new("RGB", (AVATAR_SIZE, AVATAR_SIZE), color)
        font = ImageFont.truetype(
            str(settings.BASE_DIR / "static/fonts/Neue_Haas_Grotesk_Display_Pro_75_Bold.otf"),
            AVATAR_FONT_SIZE,
        )
        ImageDraw.Draw(picture).text(
            (AVATAR_SIZE // 2, AVATAR_SIZE // 2),
            (self.name[:1] or "?").upper(),
            fill="#253246",
            font=font,
            anchor="mm",
        )
        output = BytesIO()
        picture.save(output, format="PNG")
        self.avatar.save(f"{uuid.uuid4()}.png", ContentFile(output.getvalue()), save=False)
