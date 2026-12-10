from django.contrib import admin
from .models import ActivityLog, Applicant, AssessmentRecord, AssessmentSchedule, Assessor, Qualification

admin.site.register(Qualification)
admin.site.register(Assessor)
admin.site.register(Applicant)
admin.site.register(AssessmentSchedule)
admin.site.register(AssessmentRecord)
admin.site.register(ActivityLog)
