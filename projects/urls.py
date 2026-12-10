from django.urls import path
from django.views.decorators.http import require_GET

from core.views import skill_suggestions

from . import views

app_name = "projects"
urlpatterns = [
    path("list/", views.project_list, name="list"),
    path("favorites/", views.favorites, name="favorites"),
    path("create-project/", views.edit, name="create"),
    path("skills/", require_GET(skill_suggestions), name="skills"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/edit/", views.edit, name="edit"),
    path("<int:pk>/complete/", views.complete, name="complete"),
    path("<int:pk>/toggle-favorite/", views.toggle_favorite, name="toggle_favorite"),
    path("<int:pk>/toggle-participate/", views.toggle_participate, name="toggle_participate"),
    path("<int:pk>/skills/add/", views.skill_add, name="skill_add"),
    path("<int:pk>/skills/<int:skill_id>/remove/", views.skill_remove, name="skill_remove"),
]
