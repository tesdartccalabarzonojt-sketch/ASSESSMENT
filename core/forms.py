from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import Applicant, AssessmentRecord, AssessmentSchedule, Assessor, Qualification


class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username', 'autofocus': True}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Password'}))


class QualificationForm(forms.ModelForm):
    class Meta:
        model = Qualification
        fields = ['number', 'code', 'name', 'sector', 'status']
        widgets = {
            'number': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 1'}),
            'code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. EPAS NC II'}),
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Qualification name'}),
            'sector': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Sector (optional)'}),
            'status': forms.Select(attrs={'class': 'form-control'}, choices=[('active','Active'),('inactive','Inactive')]),
        }


class AssessorForm(forms.ModelForm):
    class Meta:
        model = Assessor
        fields = ['full_name', 'accreditation_no', 'contact_number', 'email', 'qualifications', 'active']
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Full name'}),
            'accreditation_no': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Accreditation no.'}),
            'contact_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contact number'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'}),
            'qualifications': forms.SelectMultiple(attrs={'class': 'form-control'}),
            'active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ApplicantForm(forms.ModelForm):
    class Meta:
        model = Applicant
        fields = ['reference_no', 'full_name', 'sex', 'contact_number', 'email', 'address', 'qualification', 'application_type', 'requirements_complete', 'requirement_notes']
        widgets = {
            'reference_no': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Reference no.'}),
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Applicant full name'}),
            'sex': forms.Select(attrs={'class': 'form-control'}, choices=[('','Select'),('Male','Male'),('Female','Female')]),
            'contact_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contact number'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'}),
            'address': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Address'}),
            'qualification': forms.Select(attrs={'class': 'form-control'}),
            'application_type': forms.Select(attrs={'class': 'form-control'}),
            'requirements_complete': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'requirement_notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Missing requirements / notes'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['qualification'].queryset = Qualification.objects.filter(status='active').order_by('number', 'name')


class ScheduleForm(forms.ModelForm):
    class Meta:
        model = AssessmentSchedule
        fields = ['qualification', 'assessor', 'assessment_date', 'start_time', 'end_time', 'venue', 'capacity', 'status', 'notes']
        widgets = {
            'qualification': forms.Select(attrs={'class': 'form-control'}),
            'assessor': forms.Select(attrs={'class': 'form-control'}),
            'assessment_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'venue': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Venue / room'}),
            'capacity': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'status': forms.Select(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['qualification'].queryset = Qualification.objects.filter(status='active').order_by('number', 'name')
        self.fields['assessor'].queryset = Assessor.objects.filter(active=True).order_by('full_name')


class AssignApplicantForm(forms.Form):
    applicant = forms.ModelChoiceField(queryset=Applicant.objects.none(), widget=forms.Select(attrs={'class': 'form-control'}))

    def __init__(self, *args, qualification=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Applicant.objects.all().order_by('full_name')
        if qualification:
            qs = qs.filter(qualification=qualification)
        self.fields['applicant'].queryset = qs


class ResultForm(forms.ModelForm):
    class Meta:
        model = AssessmentRecord
        fields = ['attendance', 'status', 'remarks', 'certificate_no']
        widgets = {
            'attendance': forms.Select(attrs={'class': 'form-control'}),
            'status': forms.Select(attrs={'class': 'form-control'}),
            'remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'certificate_no': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Certificate no. (if competent)'}),
        }


class ImportQualificationsForm(forms.Form):
    file = forms.FileField(widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.xlsx,.xls,.csv'}))


class ImportRecordsForm(forms.Form):
    file = forms.FileField(widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.xlsx,.xls,.csv'}))
