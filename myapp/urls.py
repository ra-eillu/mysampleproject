from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('register/', views.register, name='register'),
    path('task/add/', views.add_task, name='add_task'),
    path('task/<int:pk>/delete/', views.delete_task, name='delete_task'),
    path('task/<int:pk>/start/', views.start_timer, name='start_timer'),
    path('task/<int:pk>/stop/', views.stop_timer, name='stop_timer'),
    path('task/<int:pk>/complete/', views.complete_task, name='complete_task'),
    path('sharing/toggle/', views.toggle_sharing, name='toggle_sharing'),
    path('courses/', views.course_list, name='course_list'),
    path('course/<int:course_id>/materials/', views.material_list, name='material_list'),
    path('course/<int:course_id>/upload/', views.upload_material, name='upload_material'),
    path('course/<int:course_id>/toggle-uploads/', views.toggle_uploads, name='toggle_uploads'),
    path('course/<int:course_id>/progress/', views.professor_view, name='professor_view'),
    path('courses/browse/', views.browse_courses, name='browse_courses'),
    path('course/<int:course_id>/enroll/', views.enroll, name='enroll'),
    path('course/create/', views.create_course, name='create_course'),
    path('course/<int:course_id>/delete/', views.delete_course, name='delete_course'), 
    path('course/<int:course_id>/assignments/', views.course_assignments, name='course_assignments'),
    path('course/<int:course_id>/assignments/new/', views.create_assignment, name='create_assignment'),
    path('assignment/<int:pk>/delete/', views.delete_assignment, name='delete_assignment'),
    path('task/<int:pk>/edit/', views.edit_task, name='edit_task'),
    path('profile-settings/', views.profile_settings, name='profile_settings'),
    path('material/<int:pk>/review/', views.review_material, name='review_material'),
    path('material/<int:pk>/delete/', views.delete_material, name='delete_material'),
]