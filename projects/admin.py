from django.contrib import admin

from core.models import Skill

from .models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "status", "created_at")
    list_filter = ("status", "skills")
    search_fields = ("name", "description", "owner__email")
    autocomplete_fields = ("owner",)
    filter_horizontal = ("participants", "skills")


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    search_fields = ("name",)
