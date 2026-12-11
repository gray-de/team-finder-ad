from django.db import models
from django.db.models.functions import Lower

from .constants import SKILL_NAME_MAX_LENGTH


class Skill(models.Model):
    name = models.CharField("Название", max_length=SKILL_NAME_MAX_LENGTH, unique=True)

    class Meta:
        verbose_name = "Навык"
        verbose_name_plural = "Навыки"
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(Lower("name"), name="skill_name_ci_unique")
        ]

    def __str__(self):
        return self.name
