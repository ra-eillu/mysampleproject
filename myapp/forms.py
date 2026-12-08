from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, Task, LearningMaterial, Course, Assignment
from django.utils import timezone



class RegisterForm(UserCreationForm):
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2', 'role']

    def save(self, commit=True):
        user = super().save(commit=False)

        # Pass the selected role to the profile creation signal
        user._profile_role = self.cleaned_data['role']

        if commit:
            user.save()
            self.save_m2m()

        return user

def _reject_past_due_date(form, due_date):
    """Reject a new/changed due date that's in the past; allow leaving an
    already-past date untouched when editing."""
    if not due_date:
        return due_date
    original = form.instance.due_date if form.instance.pk else None
    if due_date != original and due_date < timezone.localdate():
        raise forms.ValidationError(
            "Due date can't be in the past — choose today or a later date."
        )
    return due_date

class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'description', 'course', 'difficulty', 'due_date']
        widgets = {'due_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})}
        labels = {'course': 'Course (optional)'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].required = False
        self.fields['course'].empty_label = 'Personal task (no course)'
        self.fields['due_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_due_date(self):
        return _reject_past_due_date(self, self.cleaned_data.get('due_date'))
        

class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ['title', 'description', 'difficulty', 'due_date']
        widgets = {'due_date': forms.DateInput(attrs={'type': 'date'})}

        
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['due_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_due_date(self):
        return _reject_past_due_date(self, self.cleaned_data.get('due_date'))
        
        
class MaterialForm(forms.ModelForm):
    class Meta:
        model = LearningMaterial
        fields = ['title', 'description', 'file']
        

class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ['code', 'title', 'allow_student_uploads']
        labels = {
            'code': 'Course code (e.g. CS101)',
            'title': 'Course title',
            'allow_student_uploads': 'Allow students to upload learning materials',
        }

class ProfileSettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email']

        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }

        