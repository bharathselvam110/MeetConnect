from datetime import timedelta

from django import forms
from django.utils import timezone

from .models import Meeting


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ['title', 'description', 'scheduled_at']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'input', 'placeholder': 'e.g. Weekly project sync', 'maxlength': 200
            }),
            'description': forms.Textarea(attrs={
                'class': 'input textarea', 'placeholder': 'Optional agenda or description', 'rows': 4
            }),
            'scheduled_at': forms.DateTimeInput(attrs={
                'class': 'input', 'type': 'datetime-local'
            }, format='%Y-%m-%dT%H:%M'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['scheduled_at'].input_formats = ['%Y-%m-%dT%H:%M']
        self.fields['scheduled_at'].required = False

    def clean_scheduled_at(self):
        value = self.cleaned_data.get('scheduled_at')
        if value and value < timezone.now() - timedelta(minutes=5):
            raise forms.ValidationError('Choose a current or future time.')
        return value
