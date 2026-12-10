import json
import shutil
import tempfile
from io import BytesIO

from django.conf import settings
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from PIL import Image

from core.models import Skill
from projects.forms import ProjectForm
from projects.models import Project
from users.forms import ProfileForm
from users.models import User


class TeamFinderTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.mkdtemp()
        cls.settings_override = override_settings(MEDIA_ROOT=cls.media)
        cls.settings_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        cls.settings_override.disable()
        shutil.rmtree(cls.media)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            "owner@example.com", "TestPass2026!", name="Анна", surname="Автор"
        )
        cls.other = User.objects.create_user(
            "other@example.com", "TestPass2026!", name="Иван", surname="Участник"
        )
        cls.project = Project.objects.create(name="TeamFinder", owner=cls.owner)
        cls.project.participants.add(cls.owner)

    def post_json(self, url, data):
        return self.client.post(url, json.dumps(data), content_type="application/json")

    def test_registration_login_logout(self):
        response = self.client.post(
            "/users/register/",
            {
                "name": "Мария",
                "surname": "Тест",
                "email": "MARIA@example.com",
                "password": "StrongNew2026!",
            },
        )
        self.assertRedirects(response, "/users/login/")
        user = User.objects.get(email="maria@example.com")
        self.assertTrue(user.check_password("StrongNew2026!"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(user.avatar.storage.exists(user.avatar.name))
        with user.avatar.open("rb") as avatar:
            picture = Image.open(BytesIO(avatar.read()))
            self.assertEqual(picture.size, (160, 160))
            self.assertGreater(len(picture.getcolors(maxcolors=100000)), 1)
        self.assertRedirects(
            self.client.post(
                "/users/login/", {"email": "MARIA@example.com", "password": "StrongNew2026!"}
            ),
            "/projects/list/",
        )
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/users/logout/").status_code, 405)
        self.assertRedirects(self.client.post("/users/logout/"), "/projects/list/")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_duplicate_email_invalid_login_and_inactive_user(self):
        response = self.client.post(
            "/users/register/",
            {
                "name": "Тест",
                "surname": "Тест",
                "email": "OWNER@example.com",
                "password": "TestPass2026!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)
        response = self.client.post(
            "/users/login/", {"email": self.owner.email, "password": "wrong"}
        )
        self.assertTrue(response.context["form"].non_field_errors())
        self.owner.is_active = False
        self.owner.save()
        self.assertFalse(self.client.login(email=self.owner.email, password="TestPass2026!"))

    def test_login_next_cannot_redirect_offsite(self):
        response = self.client.post(
            "/users/login/?next=https://evil.example/",
            {"email": self.owner.email, "password": "TestPass2026!"},
        )
        self.assertRedirects(response, "/projects/list/")

    def test_public_pages_and_missing_objects(self):
        for path in (
            "/",
            "/projects/list/",
            "/users/list/",
            "/users/login/",
            "/users/register/",
            f"/users/{self.owner.pk}/",
            f"/projects/{self.project.pk}/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, follow=True).status_code, 200)
        self.assertEqual(self.client.get("/projects/999999/").status_code, 404)
        self.assertEqual(self.client.get("/users/999999/").status_code, 404)

    def test_guests_cannot_change_data(self):
        for path in (
            "/projects/create-project/",
            "/users/edit-profile/",
            "/users/change-password/",
            "/projects/favorites/",
        ):
            self.assertEqual(self.client.get(path).status_code, 302)
        for path in (
            f"/projects/{self.project.pk}/toggle-favorite/",
            f"/projects/{self.project.pk}/toggle-participate/",
            f"/projects/{self.project.pk}/complete/",
            f"/projects/{self.project.pk}/skills/add/",
            f"/users/{self.owner.pk}/skills/add/",
        ):
            self.assertEqual(self.client.post(path).status_code, 302)
        self.assertEqual(self.project.status, "open")

    def test_project_creation_editing_and_owner_membership(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            "/projects/create-project/",
            {
                "name": "Новый проект",
                "description": "Описание",
                "status": "open",
                "github_url": "https://github.com/gray-de/team-finder-ad",
            },
        )
        project = Project.objects.get(name="Новый проект")
        self.assertRedirects(response, f"/projects/{project.pk}/")
        self.assertEqual(project.owner, self.owner)
        self.assertIn(self.owner, project.participants.all())
        response = self.client.get(f"/projects/{project.pk}/edit/")
        self.assertEqual(response.context["form"].initial["name"], "Новый проект")
        self.client.post(f"/projects/{project.pk}/edit/", {"name": "Обновлён", "status": "closed"})
        project.refresh_from_db()
        self.assertEqual((project.name, project.status), ("Обновлён", "closed"))

    def test_only_owner_can_edit_complete_or_change_project_skills(self):
        self.client.force_login(self.other)
        for path in (
            f"/projects/{self.project.pk}/edit/",
            f"/projects/{self.project.pk}/complete/",
            f"/projects/{self.project.pk}/skills/add/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path, {"name": "hacked"}).status_code, 403)
        self.project.refresh_from_db()
        self.assertEqual((self.project.name, self.project.status), ("TeamFinder", "open"))

    def test_participation_and_closed_project(self):
        self.client.force_login(self.other)
        url = f"/projects/{self.project.pk}/toggle-participate/"
        self.assertTrue(self.client.post(url).json()["participant"])
        self.assertFalse(self.client.post(url).json()["participant"])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url).status_code, 400)
        response = self.client.post(f"/projects/{self.project.pk}/complete/")
        self.assertEqual(response.json()["project_status"], "closed")
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 400)
        self.assertNotIn(self.other, self.project.participants.all())

    def test_favorite_toggle_and_private_list(self):
        self.client.force_login(self.other)
        url = f"/projects/{self.project.pk}/toggle-favorite/"
        self.assertTrue(self.client.post(url).json()["favorited"])
        page = self.client.get("/projects/favorites/").context["projects"]
        self.assertEqual(list(page), [self.project])
        self.client.force_login(self.owner)
        self.assertEqual(list(self.client.get("/projects/favorites/").context["projects"]), [])
        self.client.force_login(self.other)
        self.assertFalse(self.client.post(url).json()["favorited"])

    def test_user_filters(self):
        self.other.favorites.add(self.project)
        self.project.participants.add(self.other)
        other_project = Project.objects.create(name="Второй", owner=self.other)
        other_project.participants.add(self.other)
        self.client.force_login(self.other)
        for value in ("owners-of-favorite-projects", "owners-of-participating-projects"):
            users = self.client.get("/users/list/", {"filter": value}).context["participants"]
            self.assertIn(self.owner, users)
        self.client.force_login(self.owner)
        for value in ("interested-in-my-projects", "participants-of-my-projects"):
            users = self.client.get("/users/list/", {"filter": value}).context["participants"]
            self.assertIn(self.other, users)
        self.client.logout()
        self.assertEqual(
            self.client.get("/users/list/", {"filter": "owners-of-favorite-projects"})
            .context["participants"]
            .paginator.count,
            2,
        )

    def test_pagination_order_and_query_preservation(self):
        skill = Skill.objects.create(name="C++ & Django")
        for index in range(13):
            project = Project.objects.create(name=f"Проект {index}", owner=self.owner)
            project.skills.add(skill)
            User.objects.create_user(f"user{index}@example.com", name="Имя", surname="Фамилия")
        first = self.client.get("/projects/list/", {"skill": skill.name})
        second = self.client.get("/projects/list/", {"skill": skill.name, "page": 2})
        self.assertEqual(len(first.context["page_obj"]), 12)
        self.assertEqual(len(second.context["page_obj"]), 1)
        self.assertEqual(first.context["page_obj"][0].name, "Проект 12")
        self.assertIn("skill=C%2B%2B+%26+Django", first.context["query_prefix"])
        self.assertEqual(len(self.client.get("/users/list/").context["page_obj"]), 12)
        self.assertEqual(len(self.client.get("/users/list/?page=2").context["page_obj"]), 3)
        self.assertEqual(self.client.get("/projects/list/?page=nonsense").status_code, 200)

    def test_skills_creation_duplicates_search_filter_and_removal(self):
        self.client.force_login(self.owner)
        for prefix, pk in (("users", self.owner.pk), ("projects", self.project.pk)):
            url = f"/{prefix}/{pk}/skills/add/"
            result = self.post_json(url, {"name": "Django"}).json()
            duplicate = self.post_json(url, {"name": "django"}).json()
            self.assertEqual(result["id"], duplicate["id"])
            self.assertFalse(duplicate["added"])
            self.assertFalse(duplicate["created"])
            self.assertEqual(self.client.get(f"/{prefix}/skills/?q=dj").json()[0]["name"], "Django")
            page = self.client.get(f"/{prefix}/list/?skill=Django").context["page_obj"]
            self.assertEqual(page.paginator.count, 1)
            response = self.client.post(f"/{prefix}/{pk}/skills/{result['id']}/remove/")
            self.assertEqual(response.status_code, 200)
            self.assertTrue(Skill.objects.filter(pk=result["id"]).exists())
        self.assertEqual(Skill.objects.count(), 1)

    def test_skills_limit_and_malformed_requests(self):
        for index in range(12):
            Skill.objects.create(name=f"Python{index:02}")
        response = self.client.get("/users/skills/?q=Py")
        self.assertEqual(len(response.json()), 10)
        self.assertEqual(response.json()[0]["name"], "Python00")
        self.client.force_login(self.owner)
        for data in ({"name": ""}, {"name": "a" * 125}, [], {"skill_id": "bad"}):
            self.assertEqual(
                self.post_json(f"/users/{self.owner.pk}/skills/add/", data).status_code, 400
            )
        self.assertEqual(
            self.client.post(
                f"/users/{self.owner.pk}/skills/add/", "{bad", content_type="application/json"
            ).status_code,
            400,
        )
        self.client.force_login(self.other)
        self.assertEqual(
            self.post_json(f"/users/{self.owner.pk}/skills/add/", {"name": "Python"}).status_code,
            403,
        )

    def test_profile_phone_github_email_and_stable_link(self):
        self.owner.phone = "+79991234567"
        self.owner.save()
        data = {
            "name": "Иван",
            "surname": "Петров",
            "email": self.other.email,
            "phone": "89991234567",
            "github_url": "https://github.com/user",
        }
        form = ProfileForm(data, instance=self.other)
        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)
        data["phone"] = "89997654321"
        data["github_url"] = "https://github.com.evil.example/user"
        self.assertFalse(ProfileForm(data, instance=self.other).is_valid())
        data["github_url"] = "https://github.com/user"
        self.client.force_login(self.other)
        response = self.client.post("/users/edit-profile/", data)
        self.assertRedirects(response, f"/users/{self.other.pk}/")
        self.other.refresh_from_db()
        self.assertEqual(self.other.phone, "+79997654321")
        self.assertEqual(self.owner.name, "Анна")

    def test_project_validation(self):
        for data in (
            {"name": "", "status": "open"},
            {"name": "x", "status": "bad"},
            {"name": "x", "status": "open", "github_url": "https://evil.example"},
            {"name": "x", "status": "open", "github_url": "https://github.com@evil.example"},
        ):
            self.assertFalse(ProjectForm(data).is_valid())

    def test_password_change_preserves_session_and_rejects_wrong_old_password(self):
        self.client.force_login(self.owner)
        data = {
            "old_password": "wrong",
            "new_password1": "ChangedPass2026!",
            "new_password2": "ChangedPass2026!",
        }
        response = self.client.post("/users/change-password/", data)
        self.assertIn("old_password", response.context["form"].errors)
        data["old_password"] = "TestPass2026!"
        self.assertRedirects(
            self.client.post("/users/change-password/", data), f"/users/{self.owner.pk}/"
        )
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("ChangedPass2026!"))
        self.assertEqual(self.client.get("/users/edit-profile/").status_code, 200)

    def test_csrf_and_post_only_mutations(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.post(f"/projects/{self.project.pk}/complete/").status_code, 403)
        page = client.get("/projects/list/")
        token = page.cookies["csrftoken"].value
        self.assertEqual(
            client.post(
                f"/projects/{self.project.pk}/complete/", HTTP_X_CSRFTOKEN=token
            ).status_code,
            200,
        )
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(f"/projects/{self.project.pk}/complete/").status_code, 405)

    def test_admin_pages_and_creation(self):
        admin = User.objects.create_superuser(
            "admin@example.com", "AdminPass2026!", name="Админ", surname="Тест"
        )
        self.client.force_login(admin)
        for path in (
            "/admin/",
            "/admin/users/user/",
            "/admin/users/user/add/",
            f"/admin/users/user/{self.owner.pk}/change/",
            f"/admin/users/user/{self.owner.pk}/password/",
            "/admin/projects/project/",
            "/admin/core/skill/",
        ):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        response = self.client.post(
            "/admin/users/user/add/",
            {
                "email": "created@example.com",
                "name": "Новый",
                "surname": "Аккаунт",
                "password": "CreatedPass2026!",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            User.objects.get(email="created@example.com").check_password("CreatedPass2026!")
        )

    def test_database_uniqueness(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("OWNER@example.com", name="Иное", surname="Имя")
        Skill.objects.create(name="Python")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Skill.objects.create(name="python")

    def test_database_rejects_equivalent_phones_and_email_without_save_hooks(self):
        User.objects.filter(pk=self.owner.pk).update(phone="+79991234567")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=self.other.pk).update(phone="89991234567")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=self.other.pk).update(email="OWNER@EXAMPLE.COM")

    def test_empty_post_returns_bound_forms_with_errors(self):
        paths = ["/users/register/", "/users/login/"]
        for path in paths:
            with self.subTest(path=path):
                response = self.client.post(path, {})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].is_bound)
                self.assertTrue(response.context["form"].errors)
        self.client.force_login(self.owner)
        for path in (
            "/users/edit-profile/",
            "/users/change-password/",
            "/projects/create-project/",
            f"/projects/{self.project.pk}/edit/",
        ):
            with self.subTest(path=path):
                response = self.client.post(path, {})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].is_bound)
                self.assertTrue(response.context["form"].errors)

    def test_model_validation_reports_profile_conflicts_and_invalid_phone(self):
        self.owner.phone = "+79991234567"
        self.owner.save()
        data = {
            "name": self.other.name,
            "surname": self.other.surname,
            "email": "OWNER@EXAMPLE.COM",
            "phone": "89991234567",
        }
        form = ProfileForm(data, instance=self.other)
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)
        self.assertIn("phone", form.errors)
        data.update(email=self.other.email, phone="123")
        form = ProfileForm(data, instance=self.other)
        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)

    def test_skill_name_boundaries_and_whitespace(self):
        self.client.force_login(self.owner)
        url = f"/users/{self.owner.pk}/skills/add/"
        response = self.post_json(url, {"name": "  " + "x" * 124 + "  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "x" * 124)
        for data in ({"name": " "}, {"name": "x" * 125}, {"skill_id": -1}):
            self.assertEqual(self.post_json(url, data).status_code, 400)

    def test_demo_seed_is_repeatable(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        self.assertEqual(User.objects.filter(email__endswith="@example.com").count(), 5)
        for email in ("anna@example.com", "ivan@example.com", "maria@example.com"):
            user = User.objects.get(email=email)
            self.assertEqual(user.owned_projects.count(), 1)

    def test_all_template_variants_render(self):
        self.client.force_login(self.owner)
        for version in ("1", "2", "3", "all"):
            templates = [dict(settings.TEMPLATES[0])]
            folder = "templates" if version == "all" else f"templates_var{version}"
            templates[0]["DIRS"] = [settings.BASE_DIR / folder]
            with override_settings(TEMPLATES=templates):
                for path in (
                    "/projects/list/",
                    "/users/list/",
                    "/projects/favorites/",
                    f"/users/{self.owner.pk}/",
                    f"/projects/{self.project.pk}/",
                    "/users/edit-profile/",
                    "/users/change-password/",
                    "/projects/create-project/",
                ):
                    with self.subTest(version=version, path=path):
                        self.assertEqual(self.client.get(path).status_code, 200)
