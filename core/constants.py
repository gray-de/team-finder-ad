from django.db import models

USER_NAME_MAX_LENGTH = 124
USER_ABOUT_MAX_LENGTH = 256
PHONE_MAX_LENGTH = 12
PHONE_SUBSCRIBER_LENGTH = 10
SKILL_NAME_MAX_LENGTH = 124
PROJECT_NAME_MAX_LENGTH = 200
PROJECT_STATUS_MAX_LENGTH = 6
PAGE_SIZE = 12
FIRST_PAGE = 1
SKILL_SUGGESTION_LIMIT = 10
AVATAR_SIZE = 160
AVATAR_FONT_SIZE = 82
MAX_AVATAR_BYTES = 5 * 1024 * 1024
AVATAR_COLORS = ("#d7e5df", "#dce1ef", "#e8dce8", "#efe4d4")


class ProjectStatus(models.TextChoices):
    OPEN = "open", "Открыт"
    CLOSED = "closed", "Закрыт"


class UserFilter(models.TextChoices):
    FAVORITE_OWNERS = "owners-of-favorite-projects", "Авторы избранных проектов"
    PARTICIPATING_OWNERS = (
        "owners-of-participating-projects",
        "Авторы проектов, в которых я участвую",
    )
    INTERESTED_USERS = "interested-in-my-projects", "Пользователи, которым нравятся мои проекты"
    PROJECT_PARTICIPANTS = "participants-of-my-projects", "Участники моих проектов"
