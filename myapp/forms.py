from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone
from .models import Profile, Task, LearningMaterial, Course, Assignment
from django.utils import timezone

class NoPastDeadlineMixin:
    """Blocks deadlines that are already in the past.

    The check only runs for new items, or when the deadline itself was changed,
    so an existing task that has since become overdue can still be edited."""

    def _init_min_date(self):
        inst = self.instance
        today = timezone.localdate()
        keep_old = inst.pk and inst.due_date and inst.due_date < today
        if not keep_old:  # a min on an already-past value would block saving in the browser
            self.fields['due_date'].widget.attrs['min'] = today.isoformat()

    def _check_deadline(self, cleaned):
        due_date, due_time = cleaned.get('due_date'), cleaned.get('due_time')
        if not due_date:
            return
        inst = self.instance
        unchanged = inst.pk and inst.due_date == due_date and inst.due_time == due_time
        if unchanged:
            return
        now = timezone.localtime()
        if due_date < now.date():
            self.add_error('due_date', "That date has already passed. Choose today or a later date.")
        elif due_date == now.date() and due_time and due_time <= now.time():
            self.add_error('due_time', "That time has already passed today. Choose a later time.")




class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2', 'role']

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email
    
    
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

class TaskForm(NoPastDeadlineMixin, forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'description', 'course', 'difficulty', 'due_date', 'due_time']
        widgets = {
            'due_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'due_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }
        labels = {'course': 'Course (optional)', 'due_date': 'Deadline date', 'due_time': 'Deadline time'}
        help_texts = {'due_time': 'Optional, for example 11:59 PM. Leave blank for the end of the day.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].required = False
        self.fields['course'].empty_label = 'Personal task (no course)'
        self.fields['due_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_due_date(self):
        return _reject_past_due_date(self, self.cleaned_data.get('due_date'))
        self._init_min_date()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('due_time') and not cleaned.get('due_date'):
            self.add_error('due_date', 'Choose a date for the deadline time.')
        self._check_deadline(cleaned)
        return cleaned
        

class AssignmentForm(NoPastDeadlineMixin, forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ['title', 'description', 'difficulty', 'due_date']
        widgets = {'due_date': forms.DateInput(attrs={'type': 'date'})}

        
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['due_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_due_date(self):
        return _reject_past_due_date(self, self.cleaned_data.get('due_date'))
        
        
        fields = ['title', 'description', 'difficulty', 'due_date', 'due_time']
        widgets = {
            'due_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'due_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }
        labels = {'due_date': 'Deadline date', 'due_time': 'Deadline time'}
        help_texts = {'due_time': 'Optional, for example 11:59 PM. Leave blank for the end of the day.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._init_min_date()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('due_time') and not cleaned.get('due_date'):
            self.add_error('due_date', 'Choose a date for the deadline time.')
        self._check_deadline(cleaned)
        return cleaned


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

        