from django.contrib import messages
from datetime import timedelta
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from .models import Task, TimeEntry, Course, LearningMaterial, Assignment, JoinRequest
from .forms import RegisterForm, TaskForm, MaterialForm, CourseForm, AssignmentForm

from functools import wraps
from django.db.models import Count, Q
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from .forms import ProfileSettingsForm
from django.views.decorators.http import require_POST

def is_professor(user):
    return hasattr(user, 'profile') and user.profile.role == 'professor'


def student_only(view):
    """Logged-in students only. Professors are sent back to their dashboard."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if is_professor(request.user):
            messages.error(request, "That page is for students only.")
            return redirect('dashboard')
        return view(request, *args, **kwargs)
    return wrapper


def professor_only(view):
    """Logged-in professors only."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_professor(request.user):
            messages.error(request, "That page is for professors only.")
            return redirect('dashboard')
        return view(request, *args, **kwargs)
    return wrapper

def sync_assignments(student):
    """Make sure the student has a task for every assignment in their courses.
    Covers students who joined a course (or were added in the admin) after it was assigned."""
    for a in Assignment.objects.filter(course__students=student):
        a.give_to(student)

def check_hourly_reminder(task, now=None):
    """
    Pause a task when it reaches one hour of active study time.
    The pause is recorded at the exact one-hour mark.
    """
    if task.reminder_pending_at:
        return True

    session = task.sessions.filter(ended_at__isnull=True).first()

    if not session:
        return False

    now = now or timezone.now()

    remaining_seconds = 3600 - task.checkin_seconds

    if remaining_seconds <= 0:
        reminder_time = session.started_at
    else:
        reminder_time = session.started_at + timedelta(
            seconds=remaining_seconds
        )

    if now < reminder_time:
        return False

    session.ended_at = reminder_time
    session.save(update_fields=['ended_at'])

    task.reminder_pending_at = reminder_time
    task.save(update_fields=['reminder_pending_at'])

    return True


@login_required
def dashboard(request):
    if is_professor(request.user):
        courses = request.user.courses_taught.annotate(
            student_count=Count('students', distinct=True),
            sharing_count=Count('students', filter=Q(students__profile__share_progress=True), distinct=True),
            material_count=Count('materials', distinct=True),
            pending_count=Count('materials', filter=Q(materials__status='pending'), distinct=True),
            request_count=Count('join_requests', filter=Q(join_requests__status='pending'), distinct=True),
        )
        for c in courses:
            c.ensure_join_code()    # gives older courses a code
        return render(request, 'myapp/professor_dashboard.html', {'courses': courses})

    sync_assignments(request.user)

    order = request.GET.get('order', 'hard')
    sort_field = '-difficulty' if order == 'hard' else 'difficulty'
    tasks = list(
        Task.objects.filter(student=request.user)
        .select_related('course', 'assignment__created_by')
        .prefetch_related('sessions')
        .order_by(sort_field, 'due_date', 'due_time')
    )
    
    context = {
        'todo': [t for t in tasks if t.status == 'todo'],
        'ongoing': [t for t in tasks if t.status == 'ongoing'],
        'done': [t for t in tasks if t.status == 'done'],
        'running_task': next((t for t in tasks if t.is_running), None),
        'pending_reminder': next(
            (t for t in tasks if t.reminder_pending_at),
            None
        ),
        'order': order,
    }

    return render(request, 'myapp/dashboard.html', context)




@student_only
@require_POST
def start_timer(request, pk):
    task = get_object_or_404(Task, pk=pk, student=request.user)

    if task.status == 'done' or task.reminder_pending_at:
        return redirect('dashboard')

    # Do not start another task while a reminder is pending.
    pending = Task.objects.filter(
        student=request.user,
        reminder_pending_at__isnull=False
    ).exists()

    if pending:
        return redirect('dashboard')

    now = timezone.now()

    # Stop another running task and preserve its partial hourly progress.
    other_sessions = TimeEntry.objects.filter(
        task__student=request.user,
        ended_at__isnull=True
    ).exclude(task=task).select_related('task')

    for session in other_sessions:
        other_task = session.task

        # If the other task has reached its reminder, show that reminder first.
        if check_hourly_reminder(other_task, now):
            return redirect('dashboard')

        elapsed = max(
            0,
            int((now - session.started_at).total_seconds())
        )

        session.ended_at = now
        session.save(update_fields=['ended_at'])

        other_task.checkin_seconds += elapsed
        other_task.save(update_fields=['checkin_seconds'])

    # Create a session only if this task does not already have one running.
    if not task.sessions.filter(ended_at__isnull=True).exists():
        TimeEntry.objects.create(task=task)

    task.status = 'ongoing'
    task.save(update_fields=['status'])

    return redirect('dashboard')


@student_only
@require_POST
def stop_timer(request, pk):
    task = get_object_or_404(Task, pk=pk, student=request.user)

    now = timezone.now()

    # Do not let a manual stop bypass an hourly reminder.
    if check_hourly_reminder(task, now):
        return redirect('dashboard')

    session = task.sessions.filter(ended_at__isnull=True).first()

    if session:
        elapsed = max(
            0,
            int((now - session.started_at).total_seconds())
        )

        session.ended_at = now
        session.save(update_fields=['ended_at'])

        task.checkin_seconds += elapsed
        task.save(update_fields=['checkin_seconds'])

    return redirect('dashboard')


@student_only
@require_POST
def complete_task(request, pk):
    task = get_object_or_404(Task, pk=pk, student=request.user)

    if task.status == 'done':
        return redirect('dashboard')

    now = timezone.now()

    # Close any running session.
    task.sessions.filter(ended_at__isnull=True).update(
        ended_at=now
    )

    task.status = 'done'
    task.completed_at = now
    task.reminder_pending_at = None
    task.checkin_seconds = 0

    task.save(update_fields=[
        'status',
        'completed_at',
        'reminder_pending_at',
        'checkin_seconds'
    ])

    messages.success(
        request,
        'Task completed successfully!',
        extra_tags='task-completed'
    )

    return redirect('dashboard')


@student_only
@require_POST
def trigger_reminder(request, pk):
    task = get_object_or_404(Task, pk=pk, student=request.user)

    check_hourly_reminder(task)

    return redirect('dashboard')


@student_only
@require_POST
def respond_to_reminder(request, pk):
    task = get_object_or_404(Task, pk=pk, student=request.user)

    reminder_time = task.reminder_pending_at

    if not reminder_time or task.status == 'done':
        return redirect('dashboard')

    response = request.POST.get('response')
    now = timezone.now()

    if response == 'yes':

        # Count the time spent waiting for the student's response.
        if now > reminder_time:
            TimeEntry.objects.create(
                task=task,
                started_at=reminder_time,
                ended_at=now
            )

        # Start a new active study session.
        TimeEntry.objects.create(
            task=task,
            started_at=now
        )

        task.status = 'ongoing'

    elif response == 'no':

        # Remain paused. Waiting time is not added to study time.
        task.status = 'ongoing'

    else:
        return redirect('dashboard')

    task.checkin_seconds = 0
    task.reminder_pending_at = None

    task.save(update_fields=[
        'status',
        'checkin_seconds',
        'reminder_pending_at'
    ])

    return redirect('dashboard')




@login_required
def professor_view(request, course_id):
    course = get_object_or_404(Course, pk=course_id, professor=request.user)
    # Privacy: only students who opted in
    students = course.students.filter(profile__share_progress=True)
    data = []
    for s in students:
        tasks = list(Task.objects.filter(student=s, course=course).prefetch_related('sessions'))
        data.append({
            'student': s,
            'done': sum(1 for t in tasks if t.status == 'done'),
            'ongoing': sum(1 for t in tasks if t.status == 'ongoing'),
            'todo': sum(1 for t in tasks if t.status == 'todo'),
            'overdue': [t for t in tasks if t.is_overdue],
            'late_done': sum(1 for t in tasks if t.was_completed_late),
            'slowest': sorted(tasks, key=lambda t: t.total_minutes(), reverse=True)[:3],
        })
    return render(request, 'myapp/professor_view.html', {'course': course, 'data': data})

from django.contrib import messages
from django.contrib.auth import login
from django.http import HttpResponseForbidden


def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('dashboard')
    return render(request, 'registration/register.html', {'form': form})


@student_only
def add_task(request):
    form = TaskForm(request.POST or None)
    # only show courses the student is enrolled in
    form.fields['course'].queryset = request.user.courses_enrolled.all()
    if request.method == 'POST' and form.is_valid():
        task = form.save(commit=False)
        task.student = request.user
        task.save()
        messages.success(request, 'Task created successfully!', extra_tags='task-created')
        return redirect('dashboard')
    return render(request, 'myapp/form.html', {'form': form, 'title': 'Add Task'})


@student_only
def delete_task(request, pk):
    task = get_object_or_404(Task, pk=pk, student=request.user)
    if task.assignment_id:
        messages.error(request, "Tasks assigned by a professor can't be deleted.")
    elif request.method == 'POST':
        task.delete()
    return redirect('dashboard')

@professor_only
def course_assignments(request, course_id):
    course = get_object_or_404(Course, pk=course_id, professor=request.user)
    sharing = Q(student_tasks__student__profile__share_progress=True)
    assignments = course.assignments.annotate(
        assigned=Count('student_tasks', distinct=True),
        shared=Count('student_tasks', filter=sharing, distinct=True),
        shared_done=Count('student_tasks', filter=sharing & Q(student_tasks__status='done'), distinct=True),
    ).order_by('-created_at')
    assignments = list(assignments)
    for a in assignments:
        shared_tasks = a.student_tasks.filter(student__profile__share_progress=True)
        a.overdue_count = sum(1 for t in shared_tasks if t.is_overdue)
        a.late_done_count = sum(1 for t in shared_tasks if t.was_completed_late)
    return render(request, 'myapp/course_assignments.html', {'course': course, 'assignments': assignments})


@professor_only
def create_assignment(request, course_id):
    course = get_object_or_404(Course, pk=course_id, professor=request.user)
    form = AssignmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        a = form.save(commit=False)
        a.course, a.created_by = course, request.user
        a.save()
        a.give_to_all()
        messages.success(request, f"'{a.title}' was added to {course.students.count()} student(s).")
        return redirect('course_assignments', course_id=course.pk)
    return render(request, 'myapp/form.html',
                  {'form': form, 'title': f'New To-Do for {course.code}'})

@professor_only
def edit_assignment(request, pk):
    a = get_object_or_404(Assignment, pk=pk, course__professor=request.user)
    form = AssignmentForm(request.POST or None, instance=a)
    if request.method == 'POST' and form.is_valid():
        a = form.save()
        n = a.update_students_copies()
        messages.success(request, f"'{a.title}' was updated. {n} student cop{'y' if n == 1 else 'ies'} refreshed.")
        return redirect('course_assignments', course_id=a.course_id)
    return render(request, 'myapp/form.html',
                  {'form': form, 'title': f'Edit To-Do for {a.course.code}'})

@professor_only
def delete_assignment(request, pk):
    a = get_object_or_404(Assignment, pk=pk, course__professor=request.user)
    course_id = a.course_id
    if request.method == 'POST':
        a.delete()
        messages.success(request, "To-do removed from all students.")
    return redirect('course_assignments', course_id=course_id)

@student_only
def toggle_sharing(request):
    profile = request.user.profile
    profile.share_progress = not profile.share_progress
    profile.save()
    return redirect('dashboard')


@login_required
def course_list(request):
    if request.user.profile.role == 'professor':
        courses = request.user.courses_taught.all()
    else:
        courses = request.user.courses_enrolled.all()
    return render(request, 'myapp/course_list.html', {'courses': courses})


@login_required
def material_list(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    is_prof = request.user == course.professor
    if not is_prof and not course.students.filter(pk=request.user.pk).exists():
        return HttpResponseForbidden("You are not part of this course.")

    materials = course.materials.select_related('uploaded_by').order_by('-uploaded_at')
    if not is_prof:
        materials = materials.filter(Q(status='approved') | Q(uploaded_by=request.user))
    materials = sorted(materials, key=lambda m: m.status != 'pending')   # pending first

    return render(request, 'myapp/materials.html', {
        'course': course,
        'materials': materials,
        'is_prof': is_prof,
        'can_upload': is_prof or course.allow_student_uploads,
        'pending_count': course.materials.filter(status='pending').count() if is_prof else 0,
    })


@login_required
def upload_material(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    is_prof = request.user == course.professor
    is_student = course.students.filter(pk=request.user.pk).exists()
    if not (is_prof or (is_student and course.allow_student_uploads)):
        return HttpResponseForbidden("Uploads are not allowed for this course.")

    form = MaterialForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        m = form.save(commit=False)
        m.course, m.uploaded_by = course, request.user
        if is_prof:
            m.status = 'approved'
            m.reviewed_by, m.reviewed_at = request.user, timezone.now()
            messages.success(request, "Material uploaded.")
        else:
            m.status = 'pending'
            messages.success(request, "Uploaded. It will be shown to the class after your professor approves it.")
        m.save()
        return redirect('material_list', course_id=course.pk)
    return render(request, 'myapp/form.html',
                  {'form': form, 'title': 'Upload Material', 'multipart': True})


@professor_only
def review_material(request, pk):
    m = get_object_or_404(LearningMaterial, pk=pk, course__professor=request.user)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action in ('approve', 'reject'):
            m.status = 'approved' if action == 'approve' else 'rejected'
            m.reviewed_by, m.reviewed_at = request.user, timezone.now()
            m.review_note = request.POST.get('note', '').strip()[:300] if action == 'reject' else ''
            m.save()
            messages.success(request, f"'{m.title}' was {m.get_status_display().lower()}.")
    return redirect('material_list', course_id=m.course_id)


@login_required
def delete_material(request, pk):
    m = get_object_or_404(LearningMaterial, pk=pk)
    is_prof = request.user == m.course.professor
    own_unapproved = m.uploaded_by_id == request.user.id and m.status != 'approved'
    if not (is_prof or own_unapproved):
        return HttpResponseForbidden("You can't delete this material.")
    course_id = m.course_id
    if request.method == 'POST':
        m.delete()
        messages.success(request, "Material deleted.")
    return redirect('material_list', course_id=course_id)


@login_required
def toggle_uploads(request, course_id):
    course = get_object_or_404(Course, pk=course_id, professor=request.user)
    course.allow_student_uploads = not course.allow_student_uploads
    course.save()
    return redirect('material_list', course_id=course.pk)


@student_only
def browse_courses(request):
    courses = Course.objects.exclude(students=request.user).select_related('professor')
    pending_ids = set(
        JoinRequest.objects.filter(student=request.user, status='pending')
        .values_list('course_id', flat=True)
    )
    return render(request, 'myapp/browse_courses.html',
                  {'courses': courses, 'pending_ids': pending_ids})


@student_only
@require_POST
def enroll(request, course_id):
    """Sends a join request. The professor has to approve it."""
    course = get_object_or_404(Course, pk=course_id)
    if course.students.filter(pk=request.user.pk).exists():
        messages.info(request, f"You're already in {course.code}.")
        return redirect('course_list')

    jr, created = JoinRequest.objects.get_or_create(course=course, student=request.user)
    if not created and jr.status != 'pending':      # asking again after a decline
        jr.status = 'pending'
        jr.save(update_fields=['status'])
        created = True

    if created:
        messages.success(request, f"Request sent to {course.professor.username}. You'll be added once it's approved.")
    else:
        messages.info(request, "Your request is already waiting for approval.")
    return redirect('browse_courses')


@student_only
@require_POST
def join_by_code(request):
    code = request.POST.get('code', '').strip().upper()
    course = Course.objects.filter(join_code=code).first() if code else None
    if not course:
        messages.error(request, "That join code doesn't match any course. Check it and try again.")
        return redirect('course_list')
    course.students.add(request.user)
    JoinRequest.objects.filter(course=course, student=request.user, status='pending').update(status='approved')
    messages.success(request, f"You joined {course.code}.")
    return redirect('course_list')


@professor_only
def course_requests(request, course_id):
    course = get_object_or_404(Course, pk=course_id, professor=request.user)
    pending = course.join_requests.filter(status='pending').select_related('student')
    return render(request, 'myapp/course_requests.html', {'course': course, 'requests': pending})


@professor_only
@require_POST
def decide_request(request, pk):
    jr = get_object_or_404(JoinRequest, pk=pk, course__professor=request.user)
    if request.POST.get('decision') == 'approve':
        jr.course.students.add(jr.student)
        jr.status = 'approved'
        messages.success(request, f"{jr.student.username} was added to {jr.course.code}.")
    else:
        jr.status = 'declined'
        messages.success(request, f"Declined {jr.student.username}'s request.")
    jr.save(update_fields=['status'])
    return redirect('course_requests', course_id=jr.course_id)


@professor_only
def create_course(request):
    form = CourseForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        course = form.save(commit=False)
        course.professor = request.user
        course.save()
        messages.success(request, f"Course {course.code} created.")
        return redirect('dashboard')
    return render(request, 'myapp/form.html', {'form': form, 'title': 'Create Course'})


@professor_only
def delete_course(request, course_id):
    course = get_object_or_404(Course, pk=course_id, professor=request.user)
    if request.method == 'POST':
        course.delete()
        messages.success(request, "Course deleted.")
    return redirect('dashboard')

@student_only
def edit_task(request, pk):
    task = get_object_or_404(Task, pk=pk, student=request.user)
    if task.assignment_id:
        messages.error(request, "Tasks assigned by a professor can't be edited.")
        return redirect('dashboard')

    form = TaskForm(request.POST or None, instance=task)
    form.fields['course'].queryset = request.user.courses_enrolled.all()
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Task updated.")
        return redirect('dashboard')
    return render(request, 'myapp/form.html', {'form': form, 'title': 'Edit Task'})

@login_required
def profile_settings(request):
    user = request.user

    profile_form = ProfileSettingsForm(instance=user)
    password_form = PasswordChangeForm(user)

    if request.method == 'POST':
        form_type = request.POST.get('form_type')

        if form_type == 'profile':
            profile_form = ProfileSettingsForm(
                request.POST,
                instance=user
            )

            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Profile updated successfully!')
                return redirect('profile_settings')

        elif form_type == 'password':
            password_form = PasswordChangeForm(user, request.POST)

            if password_form.is_valid():
                updated_user = password_form.save()
                update_session_auth_hash(request, updated_user)
                messages.success(request, 'Password changed successfully!')
                return redirect('profile_settings')

    return render(request, 'myapp/profile_settings.html', {
        'profile_form': profile_form,
        'password_form': password_form,
    })