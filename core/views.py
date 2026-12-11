import json

from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from .constants import FIRST_PAGE, PAGE_SIZE, SKILL_SUGGESTION_LIMIT
from .forms import SkillSelectionForm
from .models import Skill


def paginate_context(request, queryset, name):
    page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page", FIRST_PAGE))
    query = request.GET.copy()
    query.pop("page", None)
    return {
        name: page,
        "page_obj": page,
        "query_prefix": query.urlencode() + "&" if query else "",
    }


def skill_suggestions(request):
    skills = Skill.objects.filter(name__istartswith=request.GET.get("q", "").strip())[
        :SKILL_SUGGESTION_LIMIT
    ]
    return JsonResponse(list(skills.values("id", "name")), safe=False)


def add_skill(request, target):
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Некорректный JSON."}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"error": "Ожидается JSON-объект."}, status=400)
    form = SkillSelectionForm(data)
    if not form.is_valid():
        return JsonResponse({"errors": form.errors}, status=400)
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
    skill = get_object_or_404(target.skills, pk=skill_id)
    target.skills.remove(skill)
    return JsonResponse({"status": "ok"})
