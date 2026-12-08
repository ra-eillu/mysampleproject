from django.contrib import admin
from django.contrib.sessions.models import Session
from .models import Profile, Course, Task, TimeEntry, LearningMaterial, LoginRecord, Assignment

for m in (Profile, Course, Task, TimeEntry, LearningMaterial, Assignment):
    admin.site.register(m)

admin.site.register(Session)


@admin.register(LoginRecord)
class LoginRecordAdmin(admin.ModelAdmin):
    list_display = ('user', 'logged_in_at', 'ip_address')
    list_filter = ('user', 'logged_in_at')
    
admin.site.site_header = "LearnerTrace Administration"
admin.site.site_title = "LearnerTrace Admin"
admin.site.index_title = "Manage LearnerTrace"