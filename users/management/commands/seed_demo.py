from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Skill
from projects.models import Project
from users.models import User


class Command(BaseCommand):
    help = (
        "Создаёт три демонстрационных аккаунта и проекты, не меняя существующие пароли."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        profiles = [
            (
                "anna@example.com",
                "Анна",
                "Соколова",
                "Карта городских прогулок",
                "Python",
            ),
            ("ivan@example.com", "Иван", "Петров", "Трекер привычек", "Django"),
            ("maria@example.com", "Мария", "Орлова", "Обмен книгами", "JavaScript"),
        ]
        users = []
        projects = []
        for email, name, surname, title, skill_name in profiles:
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(
                    email,
                    "DemoTeam2026!",
                    name=name,
                    surname=surname,
                    about="Демонстрационный профиль для проверки TeamFinder.",
                )
            skill, _ = Skill.objects.get_or_create(name=skill_name)
            user.skills.add(skill)
            project, _ = Project.objects.get_or_create(
                owner=user,
                name=title,
                defaults={
                    "description": (
                        "Ищем единомышленников для разработки " "полезного pet-проекта."
                    ),
                    "github_url": "https://github.com/gray-de/team-finder-ad",
                },
            )
            project.participants.add(user)
            users.append(user)
            projects.append(project)
        projects[1].participants.add(users[0])
        self.stdout.write(
            self.style.SUCCESS("Демо готово: три пользователя, три проекта.")
        )
