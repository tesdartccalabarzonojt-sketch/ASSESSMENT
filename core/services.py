from datetime import datetime
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import ActivityLog, Applicant, AssessmentRecord, AssessmentSchedule, Assessor, Qualification
from .utils import cell, find_col, normalize_header, parse_status, read_tabular_upload


def log(actor, action, target=None, details=''):
    ActivityLog.objects.create(
        actor=actor if getattr(actor, 'is_authenticated', False) else None,
        action=action,
        target_type=target.__class__.__name__ if target else '',
        target_id=str(target.pk) if target else '',
        details=details,
    )


def generate_reference_no():
    base = timezone.localdate().strftime('APP-%Y%m-')
    i = 1
    while True:
        ref = f"{base}{i:04d}"
        if not Applicant.objects.filter(reference_no=ref).exists():
            return ref
        i += 1


def get_or_create_qualification_by_name(name, number=None):
    name = (name or '').strip()
    if not name:
        return None, False
    existing = Qualification.objects.filter(name__iexact=name).first()
    if existing:
        changed = False
        if number is not None and existing.number is None:
            existing.number = number
            changed = True
        if changed:
            existing.save(update_fields=['number'])
        return existing, False
    q = Qualification.objects.create(name=name, number=number, status='active')
    return q, True


def get_or_create_assessor(name, active=True):
    name = (name or '').strip()
    if not name:
        return None
    assessor, _ = Assessor.objects.get_or_create(full_name=name, defaults={'active': active})
    return assessor


def parse_time_value(value):
    if value is None:
        return None
    if hasattr(value, 'hour') and hasattr(value, 'minute'):
        return value
    text = str(value).strip()
    if not text:
        return None
    for fmt in ('%I:%M %p', '%I:%M%p', '%H:%M:%S', '%H:%M', '%I %p', '%I%p'):
        try:
            return datetime.strptime(text.upper(), fmt).time()
        except Exception:
            continue
    return None


def _clean_name(name):
    return ' '.join(str(name or '').split()).strip()


def dedupe_and_renumber_qualifications():
    """Remove duplicate qualifications (by normalized name) and resequence numbers 1..N."""
    qs = list(Qualification.objects.all().order_by('number', 'name', 'id'))
    keep_by_key = {}
    duplicates = []
    for q in qs:
        key = normalize_header(q.name)
        if not key:
            duplicates.append(q)
            continue
        if key in keep_by_key:
            duplicates.append(q)
        else:
            keep_by_key[key] = q

    # Re-point relations from duplicates to kept record, then delete duplicates.
    for dup in duplicates:
        key = normalize_header(dup.name)
        keeper = keep_by_key.get(key)
        if keeper is None:
            if not dup.applicants.exists() and not dup.records.exists() and not dup.schedules.exists() and not dup.assessors.exists():
                dup.delete()
            continue
        if dup.pk == keeper.pk:
            continue
        Applicant.objects.filter(qualification=dup).update(qualification=keeper)
        AssessmentRecord.objects.filter(qualification=dup).update(qualification=keeper)
        AssessmentSchedule.objects.filter(qualification=dup).update(qualification=keeper)
        for assessor in dup.assessors.all():
            assessor.qualifications.add(keeper)
            assessor.qualifications.remove(dup)
        # prefer cleaned display name
        dup_clean = _clean_name(dup.name)
        keep_clean = _clean_name(keeper.name)
        if dup_clean and (not keep_clean or keeper.name != keep_clean and len(dup_clean) <= len(keep_clean)):
            # prefer a clean name
            keeper.name = dup_clean
            keeper.save(update_fields=['name'])
        elif keep_clean and keeper.name != keep_clean:
            keeper.name = keep_clean
            keeper.save(update_fields=['name'])
        if keeper.number is None and dup.number is not None:
            keeper.number = dup.number
            keeper.save(update_fields=['number'])
        dup.delete()

    # Clean names + resequence numbers chronologically (1..N).
    # Keep the order supplied by the sheet (its No column) where present;
    # rows without a number fall back to import order.
    remaining = list(Qualification.objects.all())
    remaining.sort(key=lambda q: (q.number is None, q.number if q.number is not None else 0, q.id))
    for i, q in enumerate(remaining, start=1):
        cleaned = _clean_name(q.name)
        updates = {}
        if cleaned and q.name != cleaned:
            updates['name'] = cleaned
        if q.number != i:
            updates['number'] = i
        if updates:
            Qualification.objects.filter(pk=q.pk).update(**updates)
    return len(duplicates)


def _matches_header(value, aliases):
    return any(
        value == alias or value.startswith(alias + ' ') or value.endswith(' ' + alias)
        for alias in aliases
    )


def find_qualification_header(rows):
    """Return the row index that looks like the qualification header, if any."""
    aliases = ('qualification', 'course', 'title', 'program', 'training')
    for i, row in enumerate(rows[:20]):
        for value in row:
            if _matches_header(normalize_header(value), aliases):
                return i
    return None


def find_records_header(rows):
    """Return the row index of the most header-like row (titles/blank rows above it are skipped)."""
    groups = (
        ('applicant', 'candidate', 'participant', 'name', 'full name'),
        ('qualification', 'course', 'trade', 'program'),
        ('reference', 'ref', 'id'),
        ('schedule', 'date', 'assessment date'),
        ('assessor',),
        ('status', 'result'),
        ('venue', 'room', 'center', 'location'),
    )
    best_index = None
    best_score = 0
    for i, row in enumerate(rows[:20]):
        normalized = [normalize_header(value) for value in row]
        score = sum(
            1 for aliases in groups
            if any(_matches_header(value, aliases) for value in normalized)
        )
        if score > best_score:
            best_index, best_score = i, score
        if score >= 3:
            return i
    return best_index if best_score >= 2 else None


def import_qualifications(uploaded_file, actor=None):
    try:
        rows = read_tabular_upload(uploaded_file)
    except Exception as exc:
        return {'created': 0, 'updated': 0, 'skipped': 0, 'errors': [str(exc)]}
    if not rows:
        return {'created': 0, 'updated': 0, 'skipped': 0, 'errors': ['The file is empty.']}

    header_row = find_qualification_header(rows)
    if header_row is None:
        # No header: assume [No, Qualification], or a single name column.
        headers = rows[0]
        filled = [row for row in rows if any(str(value or '').strip() for value in row)]
        one_column = bool(filled) and all(
            len([value for value in row if str(value or '').strip()]) == 1 for row in filled
        )
        no_idx, name_idx = (None, 0) if one_column else (0, 1)
        start = 0
    else:
        headers = rows[header_row]
        no_idx = find_col(headers, 'no', 'number', 'id', '#')
        name_idx = find_col(headers, 'qualification', 'course', 'name', 'title', 'program', 'training')
        start = header_row + 1
        if name_idx is None:
            no_idx, name_idx = 0, 1
            start = header_row

    created = updated = skipped = 0
    errors = []
    seen = set()
    existing_keys = {normalize_header(q.name) for q in Qualification.objects.all()}

    with transaction.atomic():
        for i in range(start, len(rows)):
            row = rows[i] or []
            name = cell(row, name_idx)
            raw_no = cell(row, no_idx)
            if not name and not raw_no:
                continue
            if not name:
                skipped += 1
                errors.append(f'Row {i+1}: missing qualification name.')
                continue
            key = normalize_header(name)
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            if key in existing_keys:
                # Already exists: do not import/update.
                skipped += 1
                continue
            number = None
            if raw_no:
                try:
                    number = int(float(raw_no))
                except Exception:
                    number = None
            Qualification.objects.create(name=name.strip(), number=number, status='active')
            existing_keys.add(key)
            created += 1

        # Always normalize numbering after import.
        dedupe_and_renumber_qualifications()

    if actor:
        log(actor, 'Imported qualifications', details=f'created={created}, updated={updated}, skipped={skipped}')
    return {'created': created, 'updated': updated, 'skipped': skipped, 'errors': errors[:20]}


def import_assessment_records(uploaded_file, actor=None):
    try:
        rows = read_tabular_upload(uploaded_file)
    except Exception as exc:
        return {'created': 0, 'updated': 0, 'skipped': 0, 'errors': [str(exc)], 'mode': 'records'}
    if not rows:
        return {'created': 0, 'updated': 0, 'skipped': 0, 'errors': ['The file is empty.'], 'mode': 'records'}

    header_row = find_records_header(rows)
    if header_row is None:
        # Qualification-only sheets (No + Qualification) score low on the record
        # header check, so fall back to the qualification header detector.
        header_row = find_qualification_header(rows)
    headers = rows[header_row] if header_row is not None else rows[0]
    idx = {
        'no': find_col(headers, 'no', 'number'),
        'applicant': find_col(headers, 'applicant', 'candidate', 'name'),
        'ref': find_col(headers, 'reference', 'ref no', 'ref', 'id'),
        'qualification': find_col(headers, 'qualification', 'course', 'trade'),
        'schedule': find_col(headers, 'schedule', 'date'),
        'time': find_col(headers, 'time'),
        'assessor': find_col(headers, 'assessor'),
        'status': find_col(headers, 'status', 'result', 'remarks'),
        'venue': find_col(headers, 'venue', 'room', 'center'),
    }
    looks_like_header = header_row is not None
    start = header_row + 1 if looks_like_header else 0
    if not looks_like_header:
        # If it's your qualifications-only format, handle gracefully
        if len(headers) >= 2 and normalize_header(headers[1]) in ('qualification',):
            looks_like_header = True
            start = 1
        else:
            # fallback guesses
            idx = {'no':0,'applicant':0,'ref':1,'qualification':2,'schedule':3,'time':4,'assessor':5,'status':6,'venue':None}


    created = skipped = updated = 0
    errors = []

    # Detect a qualifications-only sheet (e.g. "No, Qualification" or
    # "No, Name of Qualification"). It must have a qualification column and no
    # record-only columns; a separate applicant "Name" column means it is a
    # records sheet, not a qualification list.
    has_record_columns = any(
        idx.get(key) is not None for key in ('ref', 'schedule', 'time', 'assessor', 'status', 'venue')
    )
    qual_col = idx.get('qualification')
    applicant_col = idx.get('applicant')
    is_qual_only = (
        qual_col is not None
        and not has_record_columns
        and (applicant_col is None or applicant_col == qual_col)
    )
    if is_qual_only:
        created_q = updated_q = skipped_q = 0
        seen = set()
        name_idx = idx['qualification'] if idx['qualification'] is not None else 1
        no_idx = idx['no'] if idx['no'] is not None else 0
        existing_keys = {normalize_header(q.name) for q in Qualification.objects.all()}
        with transaction.atomic():
            for i in range(start, len(rows)):
                row = rows[i] or []
                name = cell(row, name_idx)
                raw_no = cell(row, no_idx)
                if not name and not raw_no:
                    continue
                if not name:
                    skipped_q += 1
                    continue
                key = normalize_header(name)
                if key in seen or key in existing_keys:
                    skipped_q += 1
                    continue
                seen.add(key)
                number = None
                if raw_no:
                    try: number = int(float(raw_no))
                    except Exception: number = None
                Qualification.objects.create(name=name.strip(), number=number, status='active')
                existing_keys.add(key)
                created_q += 1
            dedupe_and_renumber_qualifications()
        if actor:
            log(actor, 'Imported qualifications', details=f'created={created_q}, updated={updated_q}, skipped={skipped_q}')
        return {'created': created_q, 'updated': updated_q, 'skipped': skipped_q, 'errors': [], 'mode': 'qualifications'}

    with transaction.atomic():
        for i in range(start, len(rows)):
            row = rows[i] or []
            applicant_name = cell(row, idx.get('applicant'))
            qualification_name = cell(row, idx.get('qualification'))
            ref = cell(row, idx.get('ref'))
            schedule_text = cell(row, idx.get('schedule'))
            time_text = cell(row, idx.get('time'))
            assessor_name = cell(row, idx.get('assessor'))
            status_text = cell(row, idx.get('status'))
            venue = cell(row, idx.get('venue'))

            if not any([applicant_name, qualification_name, ref, schedule_text, assessor_name, status_text]):
                continue
            if not qualification_name:
                skipped += 1
                errors.append(f'Row {i+1}: missing qualification.')
                continue
            if not applicant_name:
                # allow qualification-only row fallback
                get_or_create_qualification_by_name(qualification_name, number=None)
                skipped += 1
                continue

            qualification, _ = get_or_create_qualification_by_name(qualification_name)
            if not ref:
                ref = generate_reference_no()
            applicant, _created_app = Applicant.objects.get_or_create(
                reference_no=ref,
                defaults={
                    'full_name': applicant_name,
                    'qualification': qualification,
                    'application_type': 'new',
                }
            )
            changed = False
            if applicant.full_name != applicant_name and applicant_name:
                applicant.full_name = applicant_name
                changed = True
            if applicant.qualification_id != qualification.id:
                applicant.qualification = qualification
                changed = True
            if changed:
                applicant.save()

            assessor = get_or_create_assessor(assessor_name) if assessor_name else None
            schedule = None
            date_val = None
            start_time = parse_time_value(time_text)
            if schedule_text:
                for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%B %d, %Y', '%b %d, %Y', '%Y-%m-%d %H:%M'):
                    try:
                        date_val = datetime.strptime(schedule_text, fmt).date()
                        break
                    except Exception:
                        continue
                if date_val is None:
                    try:
                        date_val = datetime.fromisoformat(schedule_text[:10]).date()
                    except Exception:
                        date_val = None
            if date_val:
                # Keep the date even when the sheet has no assessor column.
                if assessor is None:
                    assessor = get_or_create_assessor('Unassigned', active=False)
                schedule, schedule_created = AssessmentSchedule.objects.get_or_create(
                    qualification=qualification,
                    assessor=assessor,
                    assessment_date=date_val,
                    venue=venue or '',
                    defaults={'capacity': 10, 'status': 'open', 'start_time': start_time}
                )
                if not schedule_created and start_time and schedule.start_time != start_time:
                    schedule.start_time = start_time
                    schedule.save(update_fields=['start_time'])
            elif assessor:
                schedule = AssessmentSchedule.objects.filter(qualification=qualification, assessor=assessor).order_by('-assessment_date').first()

            status = parse_status(status_text)
            attendance = 'present' if status in ('competent', 'not_yet_competent', 'for_compliance', 'ongoing') else ('absent' if status == 'no_show' else 'pending')
            result_date = timezone.localdate() if status in ('competent', 'not_yet_competent', 'for_compliance') else None

            # Re-importing the same sheet should not create duplicate records.
            record = AssessmentRecord.objects.filter(
                applicant=applicant, qualification=qualification, schedule=schedule
            ).first()
            if record is None:
                AssessmentRecord.objects.create(
                    applicant=applicant,
                    schedule=schedule,
                    qualification=qualification,
                    application_type=applicant.application_type,
                    status=status,
                    attendance=attendance,
                    result_date=result_date,
                )
                created += 1
            else:
                changed_fields = []
                if record.status != status:
                    record.status = status
                    changed_fields.append('status')
                if record.attendance != attendance:
                    record.attendance = attendance
                    changed_fields.append('attendance')
                if record.result_date != result_date:
                    record.result_date = result_date
                    changed_fields.append('result_date')
                if changed_fields:
                    changed_fields.append('updated_at')
                    record.save(update_fields=changed_fields)
                    updated += 1
                else:
                    skipped += 1

    if actor:
        log(actor, 'Imported assessment records', details=f'created={created}, updated={updated}, skipped={skipped}')
    return {'created': created, 'updated': updated, 'skipped': skipped, 'errors': errors[:20], 'mode': 'records'}
