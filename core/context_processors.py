from .models import AssessmentRecord

def app_context(request):
    pending = 0
    if request.user.is_authenticated:
        pending = AssessmentRecord.objects.filter(status__in=['for_admission','scheduled','for_compliance']).count()
    return {'pending_count': pending}
