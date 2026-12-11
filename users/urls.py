from django.urls import path
from django.views.decorators.http import require_GET

from core.views import skill_suggestions

from . import views

app_name = "users"
urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.sign_in, name="login"),
    path("logout/", views.sign_out, name="logout"),
    path("list/", views.participants, name="list"),
    path("edit-profile/", views.edit_profile, name="edit_profile"),
    path("change-password/", views.change_password, name="change_password"),
    path("skills/", require_GET(skill_suggestions), name="skills"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/skills/add/", views.skill_add, name="skill_add"),
    path(
        "<int:pk>/skills/<int:skill_id>/remove/",
        views.skill_remove,
        name="skill_remove",
    ),
]
