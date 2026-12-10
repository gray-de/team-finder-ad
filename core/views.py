import json

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from .models import Skill


def paginate_context(request, queryset, name):
    from django.core.paginator import Paginator

    page = Paginator(queryset, 12).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return {name: page, "page_obj": page, "query_prefix": query.urlencode() + "&" if query else ""}


def skill_suggestions(request):
    skills = Skill.objects.filter(name__istartswith=request.GET.get("q", "").strip())[:10]
    return JsonResponse(list(skills.values("id", "name")), safe=False)


def add_skill(request, target):
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError
        created = False
        if data.get("skill_id"):
            skill = get_object_or_404(Skill, pk=int(data["skill_id"]))
        else:
            name = data.get("name", "")
            if not isinstance(name, str) or not name.strip() or len(name.strip()) > 124:
                raise ValueError
            name = name.strip()
            skill = Skill.objects.filter(name__iexact=name).first()
            if skill is None:
                try:
                    with transaction.atomic():
                        skill = Skill.objects.create(name=name)
                        created = True
                except IntegrityError:
                    skill = Skill.objects.get(name__iexact=name)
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
    except (ValueError, TypeError, ValidationError):
        return JsonResponse(
            {"error": "Передайте skill_id или название до 124 символов."}, status=400
        )


def remove_skill(target, skill_id):
    skill = get_object_or_404(target.skills, pk=skill_id)
    target.skills.remove(skill)
    return JsonResponse({"status": "ok"})
