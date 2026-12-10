import hashlib
import uuid
from io import BytesIO

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.files.base import ContentFile
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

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
    name = models.CharField("Имя", max_length=124)
    surname = models.CharField("Фамилия", max_length=124)
    avatar = models.ImageField("Аватар", upload_to="avatars/")
    phone = models.CharField("Телефон", max_length=12, unique=True, null=True, blank=True)
    github_url = models.URLField("GitHub", blank=True, validators=[validate_github])
    about = models.TextField("О себе", max_length=256, blank=True)
    is_active = models.BooleanField("Активен", default=True)
    is_staff = models.BooleanField("Администратор", default=False)
    date_joined = models.DateTimeField("Дата регистрации", default=timezone.now)
    favorites = models.ManyToManyField(
        "projects.Project", related_name="interested_users", blank=True
    )
    skills = models.ManyToManyField("core.Skill", related_name="users", blank=True)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "surname"]

    class Meta:
        ordering = ("-date_joined", "-pk")
        constraints = [models.UniqueConstraint(Lower("email"), name="user_email_ci_unique")]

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
        colors = ["#d7e5df", "#dce1ef", "#e8dce8", "#efe4d4"]
        color = colors[int(hashlib.sha256(self.email.encode()).hexdigest(), 16) % len(colors)]
        picture = Image.new("RGB", (160, 160), color)
        font = ImageFont.truetype(
            str(settings.BASE_DIR / "static/fonts/Neue_Haas_Grotesk_Display_Pro_75_Bold.otf"), 82
        )
        ImageDraw.Draw(picture).text(
            (80, 80), (self.name[:1] or "?").upper(), fill="#253246", font=font, anchor="mm"
        )
        output = BytesIO()
        picture.save(output, format="PNG")
        self.avatar.save(f"{uuid.uuid4()}.png", ContentFile(output.getvalue()), save=False)
