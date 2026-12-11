from django import forms
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile

from core.constants import MAX_AVATAR_BYTES

from .models import User


class RegistrationForm(forms.ModelForm):
    password = forms.CharField(label="Пароль", strip=False, widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("name", "surname", "email", "password")

    def clean(self):
        data = super().clean()
        if data.get("password"):
            password_validation.validate_password(
                data["password"],
                User(
                    email=data.get("email", ""),
                    name=data.get("name", ""),
                    surname=data.get("surname", ""),
                ),
            )
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(label="Email")
    password = forms.CharField(label="Пароль", strip=False, widget=forms.PasswordInput)

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        if data.get("email") and data.get("password"):
            self.user = authenticate(
                self.request, email=data["email"].lower(), password=data["password"]
            )
            if self.user is None:
                raise ValidationError("Неверный email или пароль")
        return data


class ProfileForm(forms.ModelForm):
    phone = User._meta.get_field("phone").formfield(required=True)

    class Meta:
        model = User
        fields = ("name", "surname", "email", "avatar", "about", "phone", "github_url")
        widgets = {
            "avatar": forms.FileInput(),
            "about": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if isinstance(avatar, UploadedFile) and avatar.size > MAX_AVATAR_BYTES:
            raise ValidationError("Размер аватара не должен превышать 5 МБ.")
        return avatar


class AdminCreationForm(RegistrationForm):
    class Meta(RegistrationForm.Meta):
        fields = ("email", "name", "surname", "password")


class AdminChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField()

    class Meta:
        model = User
        fields = "__all__"
