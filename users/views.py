from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.models import Skill
from core.views import add_skill, paginate_context, remove_skill

from .forms import LoginForm, ProfileForm, RegistrationForm
from .models import User


@require_http_methods(["GET", "POST"])
def register(request):
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("users:login")
    return render(request, "users/register.html", {"form": form})


@require_http_methods(["GET", "POST"])
def sign_in(request):
    form = LoginForm(request.POST or None, request=request)
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        next_url = request.GET.get("next", "")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, {request.get_host()}, require_https=request.is_secure()
        ):
            return redirect(next_url)
        return redirect("projects:list")
    return render(request, "users/login.html", {"form": form})


@require_POST
def sign_out(request):
    logout(request)
    return redirect("projects:list")


@require_GET
def participants(request):
    queryset = User.objects.filter(is_active=True)
    active_filter = request.GET.get("filter", "") if request.user.is_authenticated else ""
    filters = {
        "owners-of-favorite-projects": {"owned_projects__interested_users": request.user.pk},
        "owners-of-participating-projects": {"owned_projects__participants": request.user.pk},
        "interested-in-my-projects": {"favorites__owner": request.user.pk},
        "participants-of-my-projects": {"participated_projects__owner": request.user.pk},
    }
    if active_filter in filters:
        queryset = queryset.filter(**filters[active_filter])
    skill = request.GET.get("skill", "")
    if skill:
        queryset = queryset.filter(skills__name=skill)
    context = paginate_context(request, queryset.distinct(), "participants")
    context.update(all_skills=Skill.objects.all(), active_skill=skill, active_filter=active_filter)
    return render(request, "users/participants.html", context)


@ensure_csrf_cookie
@require_GET
def detail(request, pk):
    user = get_object_or_404(
        User.objects.prefetch_related("skills", "owned_projects__participants"),
        pk=pk,
        is_active=True,
    )
    return render(request, "users/user-details.html", {"user": user})


@login_required
@require_http_methods(["GET", "POST"])
def edit_profile(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("users:detail", pk=request.user.pk)
    return render(request, "users/edit_profile.html", {"form": form})


@login_required
@require_http_methods(["GET", "POST"])
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        return redirect("users:detail", pk=user.pk)
    return render(request, "users/change_password.html", {"form": form})


@login_required
@require_POST
def skill_add(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk != request.user.pk:
        return HttpResponseForbidden()
    return add_skill(request, user)


@login_required
@require_POST
def skill_remove(request, pk, skill_id):
    user = get_object_or_404(User, pk=pk)
    if user.pk != request.user.pk:
        return HttpResponseForbidden()
    return remove_skill(user, skill_id)
