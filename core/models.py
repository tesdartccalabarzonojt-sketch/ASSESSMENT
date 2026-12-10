from django.conf import settings
from django.db import models
from django.utils import timezone


class Qualification(models.Model):
    number = models.PositiveIntegerField(null=True, blank=True)
    code = models.CharField(max_length=50, blank=True)
    name = models.CharField(max_length=255)
    sector = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=20, default='active')  # active/inactive
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['number', 'name']

    def __str__(self):
        prefix = f"{self.number}. " if self.number is not None else ""
        code = f" ({self.code})" if self.code else ""
        return f"{prefix}{self.name}{code}"


class Assessor(models.Model):
    full_name = models.CharField(max_length=200)
    accreditation_no = models.CharField(max_length=100, blank=True)
    contact_number = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    qualifications = models.ManyToManyField(Qualification, blank=True, related_name='assessors')
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['full_name']

    def __str__(self):
        return self.full_name


class Applicant(models.Model):
    APPLICATION_TYPES = [
        ('new', 'New'),
        ('reassessment', 'Reassessment'),
    ]
    reference_no = models.CharField(max_length=60, unique=True)
    full_name = models.CharField(max_length=200)
    sex = models.CharField(max_length=20, blank=True)
    contact_number = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    qualification = models.ForeignKey(Qualification, on_delete=models.PROTECT, related_name='applicants')
    application_type = models.CharField(max_length=20, choices=APPLICATION_TYPES, default='new')
    requirements_complete = models.BooleanField(default=False)
    requirement_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.full_name} ({self.reference_no})"


class AssessmentSchedule(models.Model):
    STATUS_CHOICES = [
        ('open', 'Open'),
        ('closed', 'Closed'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    qualification = models.ForeignKey(Qualification, on_delete=models.PROTECT, related_name='schedules')
    assessor = models.ForeignKey(Assessor, on_delete=models.PROTECT, related_name='schedules')
    assessment_date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    venue = models.CharField(max_length=200, blank=True)
    capacity = models.PositiveIntegerField(default=10)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='open')
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-assessment_date', '-start_time']

    def __str__(self):
        return f"{self.qualification.name} - {self.assessment_date} ({self.assessor.full_name})"

    @property
    def slots_used(self):
        return self.records.exclude(status__in=['cancelled', 'no_show']).count()

    @property
    def slots_left(self):
        return max(self.capacity - self.slots_used, 0)

    @property
    def is_full(self):
        return self.slots_left <= 0


class AssessmentRecord(models.Model):
    STATUS_CHOICES = [
        ('for_admission', 'For Admission'),
        ('scheduled', 'Scheduled'),
        ('ongoing', 'Ongoing'),
        ('for_compliance', 'For Compliance'),
        ('competent', 'Competent'),
        ('not_yet_competent', 'Not Yet Competent'),
        ('cancelled', 'Cancelled'),
        ('no_show', 'No Show'),
    ]
    ATTENDANCE_CHOICES = [
        ('pending', 'Pending'),
        ('present', 'Present'),
        ('absent', 'Absent'),
    ]
    applicant = models.ForeignKey(Applicant, on_delete=models.CASCADE, related_name='records')
    schedule = models.ForeignKey(AssessmentSchedule, on_delete=models.PROTECT, related_name='records', null=True, blank=True)
    qualification = models.ForeignKey(Qualification, on_delete=models.PROTECT, related_name='records')
    application_type = models.CharField(max_length=20, choices=Applicant.APPLICATION_TYPES, default='new')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='for_admission')
    attendance = models.CharField(max_length=20, choices=ATTENDANCE_CHOICES, default='pending')
    result_date = models.DateField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    certificate_no = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.applicant.full_name} - {self.qualification.name} ({self.status})"

    def mark_result(self, status, remarks='', certificate_no=''):
        self.status = status
        self.remarks = remarks
        self.certificate_no = certificate_no
        if status in ('competent', 'not_yet_competent', 'for_compliance'):
            self.result_date = timezone.localdate()
            if self.attendance == 'pending':
                self.attendance = 'present'
        if status == 'no_show':
            self.attendance = 'absent'
        self.save()


class ActivityLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100)
    target_type = models.CharField(max_length=50, blank=True)
    target_id = models.CharField(max_length=50, blank=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.action} - {self.created_at:%Y-%m-%d %H:%M}"
