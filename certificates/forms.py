"""
Organizer forms:
- Event creation and setup with logo upload validation (max 2MB)
- CSV upload form with file size and format constraints
"""

from django import forms
from .models import Event


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            'name', 'organizer_name', 'date', 'location', 
            'signatory_name', 'signatory_title', 'description', 'logo'
        ]
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. HackIndia 2026'}),
            'organizer_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. HackIndia Foundation'}),
            'location': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Bengaluru, India'}),
            'signatory_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Jury Chairperson'}),
            'signatory_title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Official Hackathon Jury'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'Event description...'}),
        }

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if logo and hasattr(logo, 'size'):
            if logo.size > 2 * 1024 * 1024:
                raise forms.ValidationError("Event logo file size must be under 2 MB.")
        return logo


class CSVUploadForm(forms.Form):
    event = forms.ModelChoiceField(
        queryset=Event.objects.all(),
        empty_label=None,
        widget=forms.Select(attrs={'class': 'form-input'})
    )
    csv_file = forms.FileField(
        widget=forms.FileInput(attrs={'class': 'form-input-file', 'accept': '.csv'})
    )

    def clean_csv_file(self):
        file = self.cleaned_data.get('csv_file')
        if not file.name.lower().endswith('.csv'):
            raise forms.ValidationError("Uploaded file must be a .csv file.")
        if file.size > 2 * 1024 * 1024:
            raise forms.ValidationError("CSV file exceeds maximum 2 MB limit.")
        return file
