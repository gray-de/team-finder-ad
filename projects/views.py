from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.views import paginate_context

from .forms import ProjectForm
from .models import Project


def project_queryset():
    return Project.objects.select_related("owner").prefetch_related("participants")


@ensure_csrf_cookie
@require_GET
def project_list(request):
    queryset = project_queryset()
    context = paginate_context(request, queryset, "projects")
    return render(request, "projects/project_list.html", context)


@ensure_csrf_cookie
@require_GET
def detail(request, pk):
    return render(
        request,
        "projects/project-details.html",
        {"project": get_object_or_404(project_queryset(), pk=pk)},
    )


@login_required
@require_http_methods(["GET", "POST"])
def edit(request, pk=None):
    project = get_object_or_404(Project, pk=pk) if pk else None
    if project and project.owner_id != request.user.pk:
        return HttpResponseForbidden()
    form = ProjectForm(
        request.POST if request.method == "POST" else None, instance=project
    )
    if request.method != "POST" or not form.is_valid():
        return render(
            request, "projects/create-project.html", {"form": form, "is_edit": bool(pk)}
        )
    with transaction.atomic():
        saved = form.save(commit=False)
        if project is None:
            saved.owner = request.user
        saved.save()
        saved.participants.add(saved.owner)
    return redirect("projects:detail", pk=saved.pk)


@login_required
@require_POST
@transaction.atomic
def toggle_participate(request, pk):
    project = get_object_or_404(Project.objects.select_for_update(), pk=pk)
    if project.owner_id == request.user.pk:
        return JsonResponse({"error": "Автор уже участвует в проекте."}, status=400)
    participating = project.participants.filter(pk=request.user.pk).exists()
    if project.status == Project.Status.CLOSED and not participating:
        return JsonResponse({"error": "Проект завершён."}, status=400)
    if participating:
        project.participants.remove(request.user)
    else:
        project.participants.add(request.user)
    return JsonResponse({"status": "ok", "participant": not participating})


@login_required
@require_POST
@transaction.atomic
def complete(request, pk):
    project = get_object_or_404(Project.objects.select_for_update(), pk=pk)
    if project.owner_id != request.user.pk:
        return HttpResponseForbidden()
    if project.status != Project.Status.OPEN:
        return JsonResponse({"error": "Проект уже завершён."}, status=400)
    project.status = Project.Status.CLOSED
    project.save(update_fields=["status"])
    return JsonResponse({"status": "ok", "project_status": Project.Status.CLOSED})
