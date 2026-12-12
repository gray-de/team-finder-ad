import json
import tempfile
from http import HTTPStatus
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from projects.forms import ProjectForm
from projects.models import Project
from users.forms import ProfileForm, RegistrationForm
from users.models import User

from .models import Skill
from .validators import normalize_phone, validate_github


class ValidatorTests(SimpleTestCase):
    def test_phone_normalization(self):
        for value in ("89991234567", "+79991234567"):
            with self.subTest(value=value):
                self.assertEqual(normalize_phone(value), "+79991234567")
        self.assertIsNone(normalize_phone(""))

    def test_invalid_phones(self):
        for value in ("79991234567", "+7999123456", "8abcdefghij", "+7 9991234567"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                normalize_phone(value)

    def test_github_links(self):
        for value in ("https://github.com/user/repo", "http://github.com/user"):
            with self.subTest(value=value):
                validate_github(value)

    def test_invalid_github_links_are_validation_errors(self):
        for value in (
            "https://github.com.evil.example/repo",
            "https://evil.example/github.com",
            "https://user:password@github.com/repo",
            "https://github.com:443/repo",
            "https://github.com:0/repo",
            "https://github.com:99999/repo",
            "javascript:alert(1)",
            "not a url",
        ):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_github(value)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ApplicationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.TemporaryDirectory()
        cls.media_settings = override_settings(MEDIA_ROOT=cls.media.name)
        cls.media_settings.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        try:
            super().tearDownClass()
        finally:
            cls.media_settings.disable()
            cls.media.cleanup()

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            "owner@example.com", "test-password", name="Анна", surname="Автор"
        )
        cls.other = User.objects.create_user(
            "other@example.com", "test-password", name="Иван", surname="Участник"
        )
        cls.project = Project.objects.create(name="Pet project", owner=cls.owner)
        cls.project.participants.add(cls.owner)
        cls.skill = Skill.objects.create(name="Python")
        cls.owner.skills.add(cls.skill)

    def sign_in(self, user=None):
        self.client.force_login(user or self.owner)

    def post_skill(self, payload, user=None):
        return self.client.post(
            reverse("users:skill_add", args=[(user or self.owner).pk]),
            json.dumps(payload),
            content_type="application/json",
        )

    def test_public_pages(self):
        pages = (
            ("projects:list", [], "projects/project_list.html"),
            ("projects:detail", [self.project.pk], "projects/project-details.html"),
            ("users:list", [], "users/participants.html"),
            ("users:detail", [self.owner.pk], "users/user-details.html"),
            ("users:register", [], "users/register.html"),
            ("users:login", [], "users/login.html"),
        )
        for name, args, template in pages:
            with self.subTest(page=name):
                response = self.client.get(reverse(name, args=args))
                self.assertEqual(response.status_code, HTTPStatus.OK)
                self.assertTemplateUsed(response, template)

    def test_root_redirect(self):
        self.assertRedirects(self.client.get("/"), reverse("projects:list"))
        self.assertRedirects(
            self.client.get("/project/list/"), reverse("projects:list")
        )

    def test_anonymous_cannot_change_content(self):
        paths = (
            reverse("projects:create"),
            reverse("projects:edit", args=[self.project.pk]),
            reverse("projects:complete", args=[self.project.pk]),
            reverse("projects:toggle_participate", args=[self.project.pk]),
            reverse("users:edit_profile"),
            reverse("users:change_password"),
            reverse("users:skill_add", args=[self.owner.pk]),
            reverse("users:skill_remove", args=[self.owner.pk, self.skill.pk]),
        )
        for path in paths:
            with self.subTest(path=path):
                response = self.client.post(path, {})
                self.assertEqual(response.status_code, HTTPStatus.FOUND)
                self.assertTrue(response.url.startswith(reverse("users:login")))
        self.assertEqual(Project.objects.count(), 1)
        self.assertEqual(self.owner.skills.count(), 1)

    def test_registration_hashes_password_generates_avatar_and_redirects_to_login(self):
        response = self.client.post(
            reverse("users:register"),
            {
                "name": "Ольга",
                "surname": "Тест",
                "email": "NEW@EXAMPLE.COM",
                "password": "abc123",
            },
        )
        self.assertRedirects(response, reverse("users:login"))
        user = User.objects.get(email="new@example.com")
        self.assertTrue(user.check_password("abc123"))
        self.assertTrue(user.avatar.storage.exists(user.avatar.name))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_invalid_and_empty_registration(self):
        for payload in (
            {},
            {"name": "A", "surname": "B", "email": "bad", "password": "x"},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(reverse("users:register"), payload)
                self.assertEqual(response.status_code, HTTPStatus.OK)
                self.assertTrue(response.context["form"].errors)
        self.assertEqual(User.objects.count(), 2)

    def test_duplicate_email_is_form_error(self):
        form = RegistrationForm(
            {
                "name": "A",
                "surname": "B",
                "email": self.owner.email.upper(),
                "password": "x",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertTrue(form.errors)

    def test_login_is_case_insensitive(self):
        response = self.client.post(
            reverse("users:login"),
            {"email": self.owner.email.upper(), "password": "test-password"},
        )
        self.assertRedirects(response, reverse("projects:list"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.owner.pk)

    def test_bad_password_and_blocked_user_cannot_login(self):
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        for password in ("wrong", "test-password"):
            with self.subTest(password=password):
                response = self.client.post(
                    reverse("users:login"),
                    {"email": self.owner.email, "password": password},
                )
                self.assertTrue(response.context["form"].non_field_errors())
                self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_redirect_rejects_external_hosts(self):
        for next_url, expected in (
            ("https://evil.example/", reverse("projects:list")),
            ("//evil.example/", reverse("projects:list")),
            (reverse("users:edit_profile"), reverse("users:edit_profile")),
        ):
            with self.subTest(next_url=next_url):
                response = self.client.post(
                    reverse("users:login") + "?next=" + next_url,
                    {"email": self.owner.email, "password": "test-password"},
                )
                self.assertEqual(response.url, expected)

    def test_logout_requires_post(self):
        self.sign_in()
        self.assertEqual(
            self.client.get(reverse("users:logout")).status_code,
            HTTPStatus.METHOD_NOT_ALLOWED,
        )
        self.assertRedirects(
            self.client.post(reverse("users:logout")), reverse("projects:list")
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_profile_controls_are_owner_only(self):
        url = reverse("users:detail", args=[self.owner.pk])
        self.assertNotContains(self.client.get(url), 'id="add-skill-btn"')
        self.sign_in(self.other)
        self.assertNotContains(self.client.get(url), 'id="add-skill-btn"')
        self.sign_in()
        response = self.client.get(url)
        self.assertContains(response, 'id="add-skill-btn"')
        self.assertContains(response, "Редактировать")

    def test_profile_change_is_saved_only_on_post(self):
        self.sign_in()
        url = reverse("users:edit_profile")
        self.assertEqual(
            self.client.get(url).context["form"].instance.pk, self.owner.pk
        )
        response = self.client.post(
            url,
            {
                "name": "Новое имя",
                "surname": "Автор",
                "email": "changed@example.com",
                "phone": "89991234567",
                "about": "Описание",
                "github_url": "https://github.com/user",
            },
        )
        self.assertRedirects(response, reverse("users:detail", args=[self.owner.pk]))
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.name, "Новое имя")
        self.assertEqual(self.owner.phone, "+79991234567")
        self.other.refresh_from_db()
        self.assertEqual(self.other.name, "Иван")

    def test_profile_invalid_phone_and_duplicate_normalized_phone(self):
        self.other.phone = "+79991234567"
        self.other.save()
        for phone in ("invalid", "89991234567", "+79991234567", ""):
            with self.subTest(phone=phone):
                form = ProfileForm(
                    {
                        "name": "Анна",
                        "surname": "Автор",
                        "email": self.owner.email,
                        "phone": phone,
                    },
                    instance=self.owner,
                )
                self.assertFalse(form.is_valid())

    def test_avatar_rejects_non_image(self):
        form = ProfileForm(
            {
                "name": "A",
                "surname": "B",
                "email": self.owner.email,
                "phone": "89991234567",
            },
            {
                "avatar": SimpleUploadedFile(
                    "fake.png", b"not an image", content_type="image/png"
                )
            },
            instance=self.owner,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("avatar", form.errors)

    def test_password_change_keeps_session(self):
        self.sign_in()
        response = self.client.post(
            reverse("users:change_password"),
            {
                "old_password": "test-password",
                "new_password1": "new-password",
                "new_password2": "new-password",
            },
        )
        self.assertRedirects(response, reverse("users:detail", args=[self.owner.pk]))
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("new-password"))
        self.assertEqual(
            self.client.get(reverse("users:edit_profile")).status_code, HTTPStatus.OK
        )

    def test_password_change_rejects_wrong_old_or_mismatched_new(self):
        self.sign_in()
        for old, confirmation in (("wrong", "new"), ("test-password", "different")):
            with self.subTest(old=old):
                response = self.client.post(
                    reverse("users:change_password"),
                    {
                        "old_password": old,
                        "new_password1": "new",
                        "new_password2": confirmation,
                    },
                )
                self.assertTrue(response.context["form"].errors)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("test-password"))

    def test_create_project_sets_owner_and_participant(self):
        self.sign_in()
        response = self.client.post(
            reverse("projects:create"),
            {
                "name": "New",
                "description": "Text",
                "status": "open",
                "owner": self.other.pk,
            },
        )
        project = Project.objects.get(name="New")
        self.assertRedirects(response, reverse("projects:detail", args=[project.pk]))
        self.assertEqual(project.owner, self.owner)
        self.assertQuerySetEqual(project.participants.all(), [self.owner])

    def test_project_form_rejects_invalid_fields(self):
        for payload in (
            {},
            {"name": "", "status": "open"},
            {"name": "x" * 201, "status": "open"},
            {"name": "A", "status": "unknown"},
            {"name": "A", "status": "open", "github_url": "https://evil.example/repo"},
            {
                "name": "A",
                "status": "open",
                "github_url": "https://github.com:99999/repo",
            },
        ):
            with self.subTest(payload=payload):
                self.assertFalse(ProjectForm(payload).is_valid())

    def test_project_edit_is_prefilled_and_saves(self):
        self.sign_in()
        url = reverse("projects:edit", args=[self.project.pk])
        response = self.client.get(url)
        self.assertTrue(response.context["is_edit"])
        self.assertEqual(response.context["form"].initial["name"], self.project.name)
        response = self.client.post(url, {"name": "Changed", "status": "closed"})
        self.assertRedirects(
            response, reverse("projects:detail", args=[self.project.pk])
        )
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "Changed")
        self.assertEqual(self.project.owner, self.owner)

    def test_cannot_edit_or_complete_foreign_project(self):
        self.sign_in(self.other)
        for action in ("edit", "complete"):
            with self.subTest(action=action):
                response = self.client.post(
                    reverse("projects:" + action, args=[self.project.pk]),
                    {"name": "Hacked", "status": "closed"},
                )
                self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "open")
        self.assertEqual(self.project.name, "Pet project")

    def test_complete_project(self):
        self.sign_in()
        response = self.client.post(
            reverse("projects:complete", args=[self.project.pk])
        )
        self.assertEqual(response.json(), {"status": "ok", "project_status": "closed"})
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "closed")

    def test_already_closed_project_cannot_be_completed_again(self):
        self.sign_in()
        self.project.status = "closed"
        self.project.save()
        self.assertEqual(
            self.client.post(
                reverse("projects:complete", args=[self.project.pk])
            ).status_code,
            HTTPStatus.BAD_REQUEST,
        )

    def test_participation_toggle(self):
        self.sign_in(self.other)
        url = reverse("projects:toggle_participate", args=[self.project.pk])
        self.assertTrue(self.client.post(url).json()["participant"])
        self.assertTrue(self.project.participants.filter(pk=self.other.pk).exists())
        self.assertFalse(self.client.post(url).json()["participant"])
        self.assertFalse(self.project.participants.filter(pk=self.other.pk).exists())

    def test_owner_cannot_leave_project(self):
        self.sign_in()
        response = self.client.post(
            reverse("projects:toggle_participate", args=[self.project.pk])
        )
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertTrue(self.project.participants.filter(pk=self.owner.pk).exists())

    def test_closed_project_cannot_be_joined_but_can_be_left(self):
        self.sign_in(self.other)
        self.project.status = "closed"
        self.project.save()
        url = reverse("projects:toggle_participate", args=[self.project.pk])
        self.assertEqual(self.client.post(url).status_code, HTTPStatus.BAD_REQUEST)
        self.project.participants.add(self.other)
        self.assertFalse(self.client.post(url).json()["participant"])

    def test_mutations_require_post(self):
        self.sign_in()
        for name, args in (
            ("projects:complete", [self.project.pk]),
            ("projects:toggle_participate", [self.project.pk]),
            ("users:skill_add", [self.owner.pk]),
            ("users:skill_remove", [self.owner.pk, self.skill.pk]),
        ):
            with self.subTest(name=name):
                self.assertEqual(
                    self.client.get(reverse(name, args=args)).status_code,
                    HTTPStatus.METHOD_NOT_ALLOWED,
                )

    def test_missing_objects_return_404(self):
        self.sign_in()
        for name in ("projects:detail", "projects:edit", "users:detail"):
            with self.subTest(name=name):
                self.assertEqual(
                    self.client.get(reverse(name, args=[999999])).status_code,
                    HTTPStatus.NOT_FOUND,
                )

    def test_skills_suggestions_are_public_sorted_prefix_limited(self):
        Skill.objects.bulk_create([Skill(name=f"Py{i:02}") for i in range(15)])
        Skill.objects.create(name="NotPy")
        response = self.client.get(reverse("users:skills"), {"q": "py"})
        self.assertEqual(response.status_code, HTTPStatus.OK)
        names = [item["name"] for item in response.json()]
        self.assertEqual(names, [f"Py{i:02}" for i in range(10)])
        self.assertEqual(
            self.client.post(reverse("users:skills")).status_code,
            HTTPStatus.METHOD_NOT_ALLOWED,
        )

    def test_create_skill_and_add_existing_without_duplicates(self):
        self.sign_in()
        first = self.post_skill({"name": " Django "}).json()
        self.assertTrue(first["created"])
        self.assertTrue(first["added"])
        self.assertEqual(first["name"], "Django")
        second = self.post_skill({"name": "django"}).json()
        self.assertFalse(second["created"])
        self.assertFalse(second["added"])
        self.assertEqual(first["skill_id"], second["skill_id"])
        existing = self.post_skill({"skill_id": self.skill.pk}).json()
        self.assertFalse(existing["added"])
        self.assertFalse(existing["created"])

    def test_foreign_profile_skills_cannot_be_changed(self):
        self.sign_in(self.other)
        response = self.post_skill({"name": "Django"})
        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertTrue(response.json()["error"])
        response = self.client.post(
            reverse("users:skill_remove", args=[self.owner.pk, self.skill.pk])
        )
        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertTrue(response.json()["error"])
        self.assertTrue(self.owner.skills.filter(pk=self.skill.pk).exists())
        self.assertFalse(Skill.objects.filter(name="Django").exists())

    def test_skill_endpoints_return_json_for_missing_user(self):
        self.sign_in()
        missing_pk = max(self.owner.pk, self.other.pk) + 1
        for name, args in (
            ("users:skill_add", [missing_pk]),
            ("users:skill_remove", [missing_pk, self.skill.pk]),
        ):
            with self.subTest(endpoint=name):
                response = self.client.post(
                    reverse(name, args=args),
                    json.dumps({"name": "Django"}),
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)
                self.assertEqual(response["Content-Type"], "application/json")
                self.assertTrue(response.json()["error"])
        self.assertFalse(Skill.objects.filter(name="Django").exists())
        self.assertTrue(self.owner.skills.filter(pk=self.skill.pk).exists())

    def test_removing_missing_or_unassigned_skill_returns_json(self):
        self.sign_in()
        unassigned = Skill.objects.create(name="Django")
        for skill_id in (unassigned.pk, unassigned.pk + 1):
            with self.subTest(skill_id=skill_id):
                response = self.client.post(
                    reverse("users:skill_remove", args=[self.owner.pk, skill_id])
                )
                self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)
                self.assertEqual(response["Content-Type"], "application/json")
                self.assertTrue(response.json()["error"])
        self.assertTrue(Skill.objects.filter(pk=unassigned.pk).exists())
        self.assertTrue(self.owner.skills.filter(pk=self.skill.pk).exists())

    def test_bad_skill_payloads_return_400(self):
        self.sign_in()
        for payload in (
            {},
            [],
            None,
            {"name": " "},
            {"name": "x" * 125},
            {"skill_id": 999999},
            {"skill_id": "invalid"},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(
                    self.post_skill(payload).status_code, HTTPStatus.BAD_REQUEST
                )
        response = self.client.post(
            reverse("users:skill_add", args=[self.owner.pk]),
            "{invalid",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

    def test_removing_skill_preserves_dictionary_and_other_users(self):
        self.sign_in()
        self.other.skills.add(self.skill)
        url = reverse("users:skill_remove", args=[self.owner.pk, self.skill.pk])
        self.assertEqual(self.client.post(url).status_code, HTTPStatus.OK)
        self.assertTrue(Skill.objects.filter(pk=self.skill.pk).exists())
        self.assertTrue(self.other.skills.filter(pk=self.skill.pk).exists())
        self.assertEqual(self.client.post(url).status_code, HTTPStatus.NOT_FOUND)

    def test_participant_filter_is_exact_and_public(self):
        response = self.client.get(reverse("users:list"), {"skill": "Python"})
        self.assertQuerySetEqual(response.context["participants"], [self.owner])
        self.assertContains(response, "filter-chip active")
        self.assertContains(response, "Сбросить")
        self.assertEqual(
            len(
                self.client.get(reverse("users:list"), {"skill": "python"}).context[
                    "participants"
                ]
            ),
            0,
        )

    def test_project_pagination_and_order(self):
        Project.objects.bulk_create(
            [Project(name=f"Project {i}", owner=self.owner) for i in range(13)]
        )
        response = self.client.get(reverse("projects:list"))
        self.assertEqual(len(response.context["projects"]), 12)
        expected = list(Project.objects.order_by("-created_at", "-pk")[:12])
        self.assertQuerySetEqual(response.context["projects"], expected)
        self.assertEqual(
            len(
                self.client.get(reverse("projects:list"), {"page": 2}).context[
                    "projects"
                ]
            ),
            2,
        )
        self.assertEqual(
            self.client.get(reverse("projects:list"), {"page": "bad"}).status_code,
            HTTPStatus.OK,
        )

    def test_user_pagination_preserves_skill_filter(self):
        for i in range(12):
            user = User.objects.create_user(
                f"user{i}@example.com", name="A", surname="B"
            )
            user.skills.add(self.skill)
        response = self.client.get(reverse("users:list"), {"skill": "Python"})
        self.assertEqual(len(response.context["participants"]), 12)
        self.assertContains(response, "skill=Python&amp;page=2")
        page2 = self.client.get(reverse("users:list"), {"skill": "Python", "page": 2})
        self.assertEqual(len(page2.context["participants"]), 1)
        self.assertEqual(page2.context["participants"][0], self.owner)

    def test_csrf_protects_mutations(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        for path in (
            reverse("projects:complete", args=[self.project.pk]),
            reverse("users:skill_add", args=[self.owner.pk]),
            reverse("users:logout"),
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    client.post(path, {}).status_code, HTTPStatus.FORBIDDEN
                )
        response = client.get(reverse("users:detail", args=[self.owner.pk]))
        token = response.cookies["csrftoken"].value
        response = client.post(
            reverse("users:skill_add", args=[self.owner.pk]),
            json.dumps({"name": "CSRF test"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)

    def test_database_enforces_case_insensitive_uniqueness(self):
        for create in (
            lambda: Skill.objects.create(name="python"),
            lambda: User.objects.bulk_create(
                [User(email=self.owner.email.upper(), name="A", surname="B")]
            ),
        ):
            with (
                self.subTest(create=create),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                create()

    def test_database_enforces_equivalent_phone_uniqueness(self):
        User.objects.filter(pk=self.owner.pk).update(phone="89991234567")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=self.other.pk).update(phone="+79991234567")

    def test_admin_pages_and_foreign_project_access(self):
        admin = User.objects.create_superuser(
            "admin@example.com", "password", name="Admin", surname="A"
        )
        self.sign_in(admin)
        for name, args in (
            ("admin:users_user_changelist", []),
            ("admin:users_user_add", []),
            ("admin:users_user_change", [self.owner.pk]),
            ("admin:auth_user_password_change", [self.owner.pk]),
            ("admin:projects_project_change", [self.project.pk]),
        ):
            with self.subTest(name=name):
                self.assertEqual(
                    self.client.get(reverse(name, args=args)).status_code, HTTPStatus.OK
                )

    def test_registration_name_limits(self):
        for field in ("name", "surname"):
            with self.subTest(field=field):
                data = {
                    "name": "A",
                    "surname": "B",
                    "email": "new@example.com",
                    "password": "x",
                }
                data[field] = "x" * 125
                form = RegistrationForm(data)
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_profile_about_length_limit(self):
        form = ProfileForm(
            {
                "name": "A",
                "surname": "B",
                "email": self.owner.email,
                "phone": "89991234567",
                "about": "x" * 257,
            },
            instance=self.owner,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("about", form.errors)

    def test_project_optional_fields_and_maximum_name(self):
        form = ProjectForm({"name": "x" * 200, "status": "open"})
        self.assertTrue(form.is_valid(), form.errors)

    def test_html_in_project_and_profile_is_escaped(self):
        self.project.description = '<script>alert("test")</script>'
        self.project.save()
        response = self.client.get(reverse("projects:detail", args=[self.project.pk]))
        self.assertNotContains(response, self.project.description)
        self.assertContains(response, "&lt;script&gt;")
        self.owner.about = self.project.description
        self.owner.save()
        response = self.client.get(reverse("users:detail", args=[self.owner.pk]))
        self.assertNotContains(response, self.owner.about)
        self.assertContains(response, "&lt;script&gt;")

    def test_inactive_profile_is_unavailable(self):
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        self.assertEqual(
            self.client.get(reverse("users:detail", args=[self.owner.pk])).status_code,
            HTTPStatus.NOT_FOUND,
        )

    def test_database_rejects_unknown_project_status(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Project.objects.filter(pk=self.project.pk).update(status="bad")

    def test_seed_demo_is_repeatable_without_overwriting_accounts(self):
        output = StringIO()
        call_command("seed_demo", stdout=output)
        anna = User.objects.get(email="anna@example.com")
        anna.set_password("my-custom-password")
        anna.save()
        initial = (User.objects.count(), Project.objects.count(), Skill.objects.count())
        call_command("seed_demo", stdout=output)
        self.assertEqual(
            initial,
            (User.objects.count(), Project.objects.count(), Skill.objects.count()),
        )
        anna.refresh_from_db()
        self.assertTrue(anna.check_password("my-custom-password"))
        self.assertEqual(
            User.objects.filter(
                email__in=["anna@example.com", "ivan@example.com", "maria@example.com"],
                owned_projects__isnull=False,
            )
            .distinct()
            .count(),
            3,
        )
