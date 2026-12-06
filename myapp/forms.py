from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, Task, LearningMaterial, Course, Assignment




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
        

class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ['title', 'description', 'difficulty', 'due_date']
        widgets = {'due_date': forms.DateInput(attrs={'type': 'date'})}
        
        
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