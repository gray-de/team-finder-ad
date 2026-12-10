from django import forms

from .models import Skill


class SkillSelectionForm(forms.Form):
    skill_id = forms.ModelChoiceField(queryset=Skill.objects.all(), required=False)
    name = Skill._meta.get_field("name").formfield(required=False)

    def clean(self):
        data = super().clean()
        if not self.errors and not data.get("skill_id") and not data.get("name"):
            self.add_error("name", "Укажите название навыка или выберите существующий.")
        return data
