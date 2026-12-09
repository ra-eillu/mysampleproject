from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import datetime, time
import secrets


def format_hms(total_seconds):
    """Format seconds as '1 hrs : 5 mins : 30 secs'."""
    h, rem = divmod(int(total_seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h} hrs : {m} mins : {s} secs"

class Profile(models.Model):
    ROLE_CHOICES = [('student', 'Student'), ('professor', 'Professor')]
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='student')
    # Privacy: student decides if professors may view their progress
    share_progress = models.BooleanField(default=False)


    def __str__(self):
        return f"{self.user.username} ({self.role})"




class Course(models.Model):
    code = models.CharField(max_length=20)
    title = models.CharField(max_length=150)
    professor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='courses_taught')
    students = models.ManyToManyField(User, related_name='courses_enrolled', blank=True)
    allow_student_uploads = models.BooleanField(default=False)  # professor toggle
    join_code = models.CharField(max_length=8, blank=True, db_index=True)
        

    @staticmethod
    def _new_code():
        alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'   # no 0/O/1/I, to avoid mix-ups
        while True:
            code = ''.join(secrets.choice(alphabet) for _ in range(6))
            if not Course.objects.filter(join_code=code).exists():
                return code

    def ensure_join_code(self):
        """Gives older courses a code the first time it's needed."""
        if not self.join_code:
            self.join_code = self._new_code()
            self.save(update_fields=['join_code'])
        return self.join_code

    def save(self, *args, **kwargs):
        if not self.join_code:
            self.join_code = self._new_code()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} - {self.title}"


class JoinRequest(models.Model):
    """A student asking to join a course; the professor approves or declines."""
    STATUS_CHOICES = [('pending', 'Pending'), ('approved', 'Approved'), ('declined', 'Declined')]

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='join_requests')
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='join_requests')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('course', 'student')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.username} -> {self.course.code} ({self.status})"
    

class Assignment(models.Model):
    """A to-do created by a professor and given to every student in a course."""
    DIFFICULTY_CHOICES = [(1, 'Easy'), (2, 'Medium'), (3, 'Hard')]


    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='assignments')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    difficulty = models.IntegerField(choices=DIFFICULTY_CHOICES, default=2)
    due_date = models.DateField(null=True, blank=True)
    due_time = models.TimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


    @property
    def due_at(self):
        if not self.due_date:
            return None
        return timezone.make_aware(datetime.combine(self.due_date, self.due_time or time(23, 59, 59)))

    @property
    def is_past_due(self):
        return bool(self.due_at and timezone.now() > self.due_at)


    def give_to(self, student):
        """Create this student's copy of the task if they don't have one yet."""
        task, created = Task.objects.get_or_create(
            student=student,
            assignment=self,
            defaults={
                'course': self.course,
                'title': self.title,
                'description': self.description,
                'difficulty': self.difficulty,
                'due_date': self.due_date,
                'due_time': self.due_time,
            },
        )
        return task


    def give_to_all(self):
        for student in self.course.students.all():
            self.give_to(student)

    def update_students_copies(self):
        """Push the current details to every student's copy. Status and time records are kept."""
        return self.student_tasks.update(
            title=self.title,
            description=self.description,
            difficulty=self.difficulty,
            due_date=self.due_date,
            due_time=self.due_time,
        )

    def __str__(self):
        return f"{self.course.code}: {self.title}"


class Task(models.Model):
    STATUS_CHOICES = [('todo', 'To Do'), ('ongoing', 'Ongoing'), ('done', 'Done')]
    DIFFICULTY_CHOICES = [(1, 'Easy'), (2, 'Medium'), (3, 'Hard')]


    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tasks')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, null=True, blank=True, related_name='student_tasks')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='todo')
    difficulty = models.IntegerField(choices=DIFFICULTY_CHOICES, default=2)
    due_date = models.DateField(null=True, blank=True)
    due_time = models.TimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    # Active seconds accumulated toward the next hourly reminder
    checkin_seconds = models.PositiveIntegerField(default=0)

    # Timestamp when the hourly reminder appeared
    # A value means the timer is paused and awaiting a response
    reminder_pending_at = models.DateTimeField(null=True, blank=True)
    @property
    def due_at(self):
        if not self.due_date:
            return None
        return timezone.make_aware(datetime.combine(self.due_date, self.due_time or time(23, 59, 59)))

    @property
    def is_overdue(self):
        return bool(self.due_at and self.status != 'done' and timezone.now() > self.due_at)


    def total_minutes(self):
        return sum(s.minutes() for s in self.sessions.all())


    @property
    def was_completed_late(self):
        """Done, but finished after the deadline."""
        return bool(self.status == 'done' and self.due_at and self.completed_at
                    and self.completed_at > self.due_at)

    def total_seconds(self):
        return sum(s.seconds() for s in self.sessions.all())

    def closed_seconds(self):
        """Seconds from finished sessions only (the running timer is added live in the browser)."""
        return sum(s.seconds() for s in self.sessions.all() if s.ended_at)

    def total_time_display(self):
        return format_hms(self.total_seconds())
    

    def open_session(self):
        """The currently running time entry, or None if the timer is stopped."""
        for s in self.sessions.all():
            if s.ended_at is None:
                return s
        return None

    @property
    def is_running(self):
        return self.open_session() is not None

    @property
    def running_since(self):
        s = self.open_session()
        return s.started_at if s else None
    
    def __str__(self):
        return self.title




class TimeEntry(models.Model):
    """One start/stop work session on a task."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='sessions')
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)


    def minutes(self):
        end = self.ended_at or timezone.now()
        return round((end - self.started_at).total_seconds() / 60, 1)
    
    
    def seconds(self):
        end = self.ended_at or timezone.now()
        return max(0, int((end - self.started_at).total_seconds()))




class LearningMaterial(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='materials')
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    file = models.FileField(upload_to='materials/')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    STATUS_CHOICES = [('pending', 'Pending review'), ('approved', 'Approved'), ('rejected', 'Rejected')]
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='approved')
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='reviewed_materials')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True)

    def __str__(self):
        return self.title
   
   
class LoginRecord(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='login_records')
    logged_in_at = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)


    class Meta:
        ordering = ['-logged_in_at']


    def __str__(self):
        return f"{self.user.username} at {self.logged_in_at:%Y-%m-%d %H:%M}"
    

class FailedLoginAttempt(models.Model):
    username = models.CharField(max_length=150, blank=True)   # what was typed in the username box
    attempted_at = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-attempted_at']

    def __str__(self):
        return f"Failed: {self.username or '(blank)'} at {self.attempted_at:%Y-%m-%d %H:%M}"