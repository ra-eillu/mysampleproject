from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone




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


    def __str__(self):
        return f"{self.code} - {self.title}"


class Assignment(models.Model):
    """A to-do created by a professor and given to every student in a course."""
    DIFFICULTY_CHOICES = [(1, 'Easy'), (2, 'Medium'), (3, 'Hard')]


    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='assignments')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    difficulty = models.IntegerField(choices=DIFFICULTY_CHOICES, default=2)
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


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
            },
        )
        return task


    def give_to_all(self):
        for student in self.course.students.all():
            self.give_to(student)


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
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)


    def total_minutes(self):
        return sum(s.minutes() for s in self.sessions.all())

    @property
    def is_overdue(self):
        """
        True only while the task is still open (todo/ongoing) and its due
        date has passed.
        """
        if not self.due_date or self.status == 'done':
            return False
        return self.due_date < timezone.localdate()

    @property
    def was_completed_late(self):
        """
        True once the task is Done, if it was actually finished after its
        due date.
        """
        if not self.due_date or self.status != 'done' or not self.completed_at:
            return False
        return timezone.localtime(self.completed_at).date() > self.due_date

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




class LearningMaterial(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='materials')
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    file = models.FileField(upload_to='materials/')
    uploaded_at = models.DateTimeField(auto_now_add=True)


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