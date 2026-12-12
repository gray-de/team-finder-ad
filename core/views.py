import json
from http import HTTPStatus

from django.http import JsonResponse

from .constants import SKILL_SUGGESTION_LIMIT
from .forms import SkillSelectionForm
from .models import Skill


def skill_suggestions(request):
    skills = Skill.objects.filter(name__istartswith=request.GET.get("q", "").strip())[
        :SKILL_SUGGESTION_LIMIT
    ]
    return JsonResponse(list(skills.values("id", "name")), safe=False)


def add_skill(request, target):
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse(
            {"error": "Некорректный JSON."}, status=HTTPStatus.BAD_REQUEST
        )
    if not isinstance(data, dict):
        return JsonResponse(
            {"error": "Ожидается JSON-объект."}, status=HTTPStatus.BAD_REQUEST
        )
    form = SkillSelectionForm(data)
    if not form.is_valid():
        return JsonResponse({"errors": form.errors}, status=HTTPStatus.BAD_REQUEST)
    created = False
    skill = form.cleaned_data["skill_id"]
    if skill is None:
        name = form.cleaned_data["name"]
        skill, created = Skill.objects.get_or_create(
            name__iexact=name, defaults={"name": name}
        )
    added = not target.skills.filter(pk=skill.pk).exists()
    target.skills.add(skill)
    return JsonResponse(
        {
            "id": skill.pk,
            "skill_id": skill.pk,
            "name": skill.name,
            "created": created,
            "added": added,
        }
    )


def remove_skill(target, skill_id):
    skill = target.skills.filter(pk=skill_id).first()
    if skill is None:
        return JsonResponse({"error": "Навык не найден."}, status=HTTPStatus.NOT_FOUND)
    target.skills.remove(skill)
    return JsonResponse({"status": "ok"})
