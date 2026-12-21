from django.contrib import messages
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
import csv
import os
import re
from django.conf import settings
from django.utils import timezone
from django.views.decorators.http import require_POST

from .assessment_data import ASSESSMENT_CENTERS, ASSESSMENT_FEES
from .forms import ImportQualificationsForm, ImportRecordsForm
from .models import ActivityLog, Applicant, AssessmentRecord, AssessmentSchedule, Assessor, Qualification
from .services import import_assessment_records, import_qualifications, log, dedupe_and_renumber_qualifications


def _assessment_process_steps():
    # IMPORTANT: The instructional video currently covers only Processes 1-4.
    return [
        {'number': 'Step 1', 'title': "Application and Encoding of Candidate's Profile", 'description': "Confirm the qualification, submit requirements, and have the candidate's profile encoded for assessment scheduling."},
        {'number': 'Step 2', 'title': 'Organization and Preparation for Competency Assessment', 'description': "Assessment documents, schedules, and resources are organized to prepare candidates and assessors."},
        {'number': 'Step 3', 'title': 'Preparation of Accredited Assessment Center for Competency Assessment', 'description': "The accredited assessment center, tools, equipment, and venue are checked and prepared before assessment."},
        {'number': 'Step 4', 'title': 'Conduct of Competency Assessment', 'description': "Qualified assessors administer the competency assessment using approved tools and established standards."},
    ]


def dashboard(request):
    provinces = sorted({c.get('province','') for c in ASSESSMENT_CENTERS if c.get('province')})
    context = {
        'page': 'dashboard',
        'assessment_centers': ASSESSMENT_CENTERS,
        'assessment_fees': ASSESSMENT_FEES,
        'assessment_provinces': provinces,
        'process_video': {
            'title': 'TESDA RTC CALABARZON – Assessment and Certification Process',
            'src': 'core/videos/assessment-certification-process.mp4',
            'note': 'This instructional video covers Steps 1 to 4 of the TESDA Assessment and Certification Process.',
        },
        'assessment_process_steps': _assessment_process_steps(),
    }
    return render(request, 'core/dashboard.html', context)


def process_video(request):
    context = {
        'page': 'process_video',
        'process_video': {
            'title': 'TESDA RTC CALABARZON – Assessment and Certification Process',
            'src': 'core/videos/assessment-certification-process.mp4',
            'note': 'This instructional video covers Steps 1 to 4 of the TESDA Assessment and Certification Process.',
        },
        'assessment_process_steps': _assessment_process_steps(),
    }
    return render(request, 'core/process_video.html', context)


def qualifications_list(request):
    q = (request.GET.get('q') or '').strip()
    dedupe_and_renumber_qualifications()
    items = Qualification.objects.all().order_by('number', 'name', 'id')
    if q:
        items = items.filter(Q(name__icontains=q) | Q(code__icontains=q) | Q(sector__icontains=q))
    items = items.annotate(applicant_count=Count('applicants', distinct=True), record_count=Count('records', distinct=True))
    return render(request, 'core/qualifications.html', {'page': 'qualifications', 'items': items, 'q': q, 'import_form': ImportQualificationsForm()})


@require_POST
def qualifications_import(request):
    form = ImportQualificationsForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, 'Please select an Excel/CSV file to import.')
        return redirect('qualifications')
    result = import_qualifications(form.cleaned_data['file'], actor=None)
    msg = f"Import complete: {result['created']} added, {result.get('skipped',0)} skipped (already existing/duplicate/invalid)."
    if result.get('errors'):
        msg += ' Issues: ' + ' | '.join(result['errors'][:3])
    if result.get('created') or result.get('skipped'):
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    return redirect('qualifications')


def assessors_list(request):
    q = (request.GET.get('q') or '').strip()
    items = Assessor.objects.prefetch_related('qualifications').all()
    if q:
        items = items.filter(Q(full_name__icontains=q) | Q(accreditation_no__icontains=q))
    return render(request, 'core/assessors.html', {'page': 'assessors', 'items': items, 'q': q})


def _filtered_records(request):
    records = AssessmentRecord.objects.select_related('applicant', 'qualification', 'schedule', 'schedule__assessor').all()
    q = (request.GET.get('q') or '').strip()
    status = (request.GET.get('status') or '').strip()
    qualification = (request.GET.get('qualification') or '').strip()
    date_from = (request.GET.get('date_from') or '').strip()
    date_to = (request.GET.get('date_to') or '').strip()
    if q:
        records = records.filter(
            Q(applicant__full_name__icontains=q) |
            Q(applicant__reference_no__icontains=q) |
            Q(qualification__name__icontains=q) |
            Q(schedule__assessor__full_name__icontains=q)
        )
    if status:
        records = records.filter(status=status)
    if qualification:
        records = records.filter(qualification_id=qualification)
    if date_from:
        records = records.filter(schedule__assessment_date__gte=date_from)
    if date_to:
        records = records.filter(schedule__assessment_date__lte=date_to)
    return records, {'q': q, 'status': status, 'qualification': qualification, 'date_from': date_from, 'date_to': date_to}


def applicants_list(request):
    records, filters = _filtered_records(request)
    return render(request, 'core/applicants.html', {
        'page': 'applicants',
        'records': records[:300],
        'filters': filters,
        'status_choices': AssessmentRecord.STATUS_CHOICES,
        'qualifications': Qualification.objects.order_by('number', 'name'),
        'import_form': ImportRecordsForm(),
    })


@require_POST
def records_import(request):
    form = ImportRecordsForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, 'Please select an Excel/CSV file to import.')
        return redirect(request.POST.get('next') or 'applicants')
    result = import_assessment_records(form.cleaned_data['file'], actor=None)
    if result.get('mode') == 'qualifications':
        msg = f"Import complete: {result['created']} qualifications added, {result.get('skipped',0)} skipped (already existing/duplicate/invalid)."
    else:
        msg = f"Imported records: {result['created']} added, {result.get('updated',0)} updated, {result.get('skipped',0)} skipped."
    if result.get('errors'):
        msg += ' Issues: ' + ' | '.join(result['errors'][:3])
    if result.get('created') or result.get('updated') or result.get('skipped'):
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    return redirect(request.POST.get('next') or 'applicants')


def schedules_list(request):
    schedules = AssessmentSchedule.objects.select_related('qualification', 'assessor').annotate(record_count=Count('records'))
    q = (request.GET.get('q') or '').strip()
    status = (request.GET.get('status') or '').strip()
    if q:
        schedules = schedules.filter(Q(qualification__name__icontains=q) | Q(assessor__full_name__icontains=q) | Q(venue__icontains=q))
    if status:
        schedules = schedules.filter(status=status)
    return render(request, 'core/schedules.html', {'page': 'schedules', 'schedules': schedules, 'q': q, 'status': status, 'status_choices': AssessmentSchedule.STATUS_CHOICES, 'import_form': ImportRecordsForm()})


def schedule_detail(request, pk):
    schedule = get_object_or_404(AssessmentSchedule.objects.select_related('qualification', 'assessor'), pk=pk)
    records = schedule.records.select_related('applicant', 'qualification').order_by('applicant__full_name')
    return render(request, 'core/schedule_detail.html', {
        'page': 'schedules',
        'schedule': schedule,
        'records': records,
        'result_choices': AssessmentRecord.STATUS_CHOICES,
    })


def reports(request):
    records, filters = _filtered_records(request)
    total = records.count()
    competent = records.filter(status='competent').count()
    nyc = records.filter(status='not_yet_competent').count()
    for_compliance = records.filter(status='for_compliance').count()
    scheduled = records.filter(status='scheduled').count()
    ongoing = records.filter(status='ongoing').count()
    cancelled = records.filter(status__in=['cancelled', 'no_show']).count()
    by_qualification = records.values('qualification__name').annotate(
        total=Count('id'),
        competent=Count('id', filter=Q(status='competent')),
        nyc=Count('id', filter=Q(status='not_yet_competent')),
        compliance=Count('id', filter=Q(status='for_compliance')),
    ).order_by('qualification__name')
    return render(request, 'core/reports.html', {
        'page': 'reports',
        'records': records[:500],
        'filters': filters,
        'status_choices': AssessmentRecord.STATUS_CHOICES,
        'qualifications': Qualification.objects.order_by('number', 'name'),
        'total': total,
        'competent': competent,
        'nyc': nyc,
        'for_compliance': for_compliance,
        'scheduled': scheduled,
        'ongoing': ongoing,
        'cancelled': cancelled,
        'by_qualification': by_qualification,
    })


def export_records_csv(request):
    records, _filters = _filtered_records(request)
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="assessment_records.csv"'
    writer = csv.writer(response)
    writer.writerow(['Reference No', 'Applicant Name', 'Qualification', 'Application Type', 'Schedule Date', 'Assessor', 'Venue', 'Attendance', 'Status', 'Result Date', 'Certificate No', 'Remarks'])
    for r in records.select_related('applicant', 'qualification', 'schedule', 'schedule__assessor'):
        writer.writerow([
            r.applicant.reference_no,
            r.applicant.full_name,
            r.qualification.name,
            r.get_application_type_display(),
            r.schedule.assessment_date.isoformat() if r.schedule and r.schedule.assessment_date else '',
            r.schedule.assessor.full_name if r.schedule and r.schedule.assessor_id else '',
            r.schedule.venue if r.schedule else '',
            r.get_attendance_display(),
            r.get_status_display(),
            r.result_date.isoformat() if r.result_date else '',
            r.certificate_no,
            r.remarks,
        ])
    return response


def assessment_video(request):
    # Serve the assessment process video with HTTP Range support for seeking.
    video_path = settings.BASE_DIR / 'core' / 'static' / 'core' / 'videos' / 'assessment-certification-process.mp4'
    if not video_path.exists():
        raise Http404('Video not found')
    size = video_path.stat().st_size
    content_type = 'video/mp4'
    range_header = request.META.get('HTTP_RANGE', '').strip()

    if range_header:
        m = re.match(r'bytes=(\d+)-(\d*)', range_header)
        if m:
            start = int(m.group(1))
            if start >= size:
                resp = HttpResponse(status=416)
                resp['Content-Range'] = f'bytes */{size}'
                return resp
            if m.group(2):
                end = int(m.group(2))
            else:
                # Cap open-ended ranges so browser issues follow-up range requests (keeps seeking responsive).
                end = min(start + (2 * 1024 * 1024) - 1, size - 1)
            end = min(end, size - 1)
            if start > end:
                resp = HttpResponse(status=416)
                resp['Content-Range'] = f'bytes */{size}'
                return resp
            length = end - start + 1
            with open(video_path, 'rb') as f:
                f.seek(start)
                data = f.read(length)
            resp = HttpResponse(data, status=206, content_type=content_type)
            resp['Content-Range'] = f'bytes {start}-{end}/{size}'
            resp['Accept-Ranges'] = 'bytes'
            resp['Content-Length'] = str(length)
            resp['Content-Disposition'] = 'inline; filename="assessment-certification-process.mp4"'
            return resp

    # No Range: stream full file (browser can still seek via subsequent Range requests).
    resp = FileResponse(open(video_path, 'rb'), content_type=content_type)
    resp['Accept-Ranges'] = 'bytes'
    resp['Content-Length'] = str(size)
    resp['Content-Disposition'] = 'inline; filename="assessment-certification-process.mp4"'
    return resp
