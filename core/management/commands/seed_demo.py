from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, time
from core.models import Qualification, Assessor, Applicant, AssessmentSchedule, AssessmentRecord


class Command(BaseCommand):
    help = 'Seed demo data for the Assessment Center system'

    def handle(self, *args, **options):
        quals = [
            (1, 'Electrical Installation and Maintenance NC II'),
            (2, 'Driving NC II'),
            (3, 'Bread and Pastry Production NC II'),
            (4, 'Computer Systems Servicing NC II'),
        ]
        q_objs = []
        for no, name in quals:
            q, _ = Qualification.objects.get_or_create(name=name, defaults={'number': no, 'status': 'active'})
            if q.number is None:
                q.number = no
                q.save(update_fields=['number'])
            q_objs.append(q)

        a1, _ = Assessor.objects.get_or_create(full_name='Maria Santos', defaults={'accreditation_no': 'AC-2024-001', 'contact_number': '09170000001', 'active': True})
        a2, _ = Assessor.objects.get_or_create(full_name='Jose Reyes', defaults={'accreditation_no': 'AC-2024-002', 'contact_number': '09170000002', 'active': True})
        a1.qualifications.set([q_objs[0], q_objs[3]])
        a2.qualifications.set([q_objs[1], q_objs[2]])

        today = timezone.localdate()
        s1, _ = AssessmentSchedule.objects.get_or_create(qualification=q_objs[0], assessor=a1, assessment_date=today + timedelta(days=2), defaults={'venue': 'Assessment Room 1', 'capacity': 10, 'status': 'open', 'start_time': time(8,0), 'end_time': time(17,0)})
        s2, _ = AssessmentSchedule.objects.get_or_create(qualification=q_objs[1], assessor=a2, assessment_date=today + timedelta(days=5), defaults={'venue': 'Driving Area', 'capacity': 8, 'status': 'open', 'start_time': time(9,0), 'end_time': time(16,0)})

        applicants = [
            ('APP-2026-0001', 'Juan Dela Cruz', q_objs[0], 'new'),
            ('APP-2026-0002', 'Ana Reyes', q_objs[0], 'new'),
            ('APP-2026-0003', 'Mark Villanueva', q_objs[1], 'reassessment'),
            ('APP-2026-0004', 'Lea Mendoza', q_objs[2], 'new'),
        ]
        created_records = 0
        for ref, name, qual, app_type in applicants:
            ap, _ = Applicant.objects.get_or_create(reference_no=ref, defaults={'full_name': name, 'qualification': qual, 'application_type': app_type, 'requirements_complete': True})
            rec, created = AssessmentRecord.objects.get_or_create(
                applicant=ap, qualification=qual, schedule=s1 if qual == q_objs[0] else (s2 if qual == q_objs[1] else None),
                defaults={'application_type': app_type, 'status': 'scheduled' if qual in (q_objs[0], q_objs[1]) else 'for_admission', 'attendance': 'pending'}
            )
            if created:
                created_records += 1

        # one completed result
        rec = AssessmentRecord.objects.filter(applicant__reference_no='APP-2026-0001').first()
        if rec:
            rec.status = 'competent'
            rec.attendance = 'present'
            rec.result_date = today
            rec.certificate_no = 'CERT-2026-0001'
            rec.remarks = 'Demonstrated required competencies.'
            rec.save()

        self.stdout.write(self.style.SUCCESS(f'Demo data ready. Qualifications={Qualification.objects.count()} Assessors={Assessor.objects.count()} Applicants={Applicant.objects.count()} Schedules={AssessmentSchedule.objects.count()} Records={AssessmentRecord.objects.count()} (new records {created_records})'))
