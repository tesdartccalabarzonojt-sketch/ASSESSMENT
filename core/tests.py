import unittest
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from openpyxl import Workbook

from .models import Applicant, AssessmentRecord, AssessmentSchedule, Assessor, Qualification

try:
    import xlwt
except ImportError:  # test-only fixture builder for legacy .xls files
    xlwt = None


def xlsx_bytes(rows):
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def csv_bytes(text):
    return text.encode('utf-8')


def xls_bytes(rows):
    import xlwt

    wb = xlwt.Workbook()
    ws = wb.add_sheet('Sheet1')
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            ws.write(r, c, value)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def upload(name, data):
    return SimpleUploadedFile(name, data, content_type='application/octet-stream')


class QualificationImportTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_xlsx_import_numbers_and_dedupes(self):
        data = xlsx_bytes([
            ['No', 'Qualification'],
            [5, 'Driving NC II'],
            [2, 'Bread and Pastry Production NC II'],
            [9, 'driving nc ii'],          # duplicate (case/spacing)
            [1, 'Computer Systems Servicing NC II'],
        ])
        resp = self.client.post('/qualifications/import/', {'file': upload('quals.xlsx', data)})
        self.assertEqual(resp.status_code, 302)
        names = list(Qualification.objects.order_by('number').values_list('name', flat=True))
        self.assertEqual(names, [
            'Computer Systems Servicing NC II',
            'Bread and Pastry Production NC II',
            'Driving NC II',
        ])
        self.assertEqual(list(Qualification.objects.order_by('number').values_list('number', flat=True)), [1, 2, 3])

    def test_csv_import(self):
        data = csv_bytes('No,Qualification\n1,"Electrical Installation and Maintenance NC II"\n2,Driving NC II\n')
        resp = self.client.post('/qualifications/import/', {'file': upload('quals.csv', data)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Qualification.objects.count(), 2)
        self.assertEqual(Qualification.objects.get(name='Driving NC II').number, 2)

    def test_reimport_skips_existing(self):
        Qualification.objects.create(name='Driving NC II', number=1)
        data = xlsx_bytes([['No', 'Qualification'], [1, 'Driving NC II'], [2, 'Cookery NC II']])
        self.client.post('/qualifications/import/', {'file': upload('quals.xlsx', data)})
        self.assertEqual(Qualification.objects.count(), 2)
        self.assertTrue(Qualification.objects.filter(name='Cookery NC II', number=2).exists())

    def test_blank_and_headerless_file_does_not_crash(self):
        data = xlsx_bytes([['No', 'Qualification'], [None, None]])
        resp = self.client.post('/qualifications/import/', {'file': upload('empty.xlsx', data)})
        self.assertEqual(resp.status_code, 302)

    @unittest.skipIf(xlwt is None, 'xlwt is only needed to build .xls test fixtures')
    def test_xls_import(self):
        data = xls_bytes([
            ['No', 'Qualification'],
            [1, 'Driving NC II'],
            [2, 'Cookery NC II'],
        ])
        resp = self.client.post('/qualifications/import/', {'file': upload('quals.xls', data)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Qualification.objects.count(), 2)
        self.assertEqual(Qualification.objects.get(name='Cookery NC II').number, 2)

    def test_name_of_qualification_header_is_qualification_list(self):
        data = xlsx_bytes([
            ['No', 'Name of Qualification'],
            [1, 'Driving NC II'],
            [2, 'Cookery NC II'],
        ])
        resp = self.client.post('/qualifications/import/', {'file': upload('name-quals.xlsx', data)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Qualification.objects.count(), 2)

    def test_name_plus_qualification_is_records_sheet(self):
        data = xlsx_bytes([
            ['Name', 'Qualification'],
            ['Juan Cruz', 'Driving NC II'],
        ])
        self.client.post('/records/import/', {'file': upload('name-records.xlsx', data)})
        self.assertEqual(Qualification.objects.count(), 1)
        self.assertEqual(Applicant.objects.filter(full_name='Juan Cruz').count(), 1)
        self.assertEqual(AssessmentRecord.objects.count(), 1)

    def test_title_row_above_header_is_skipped(self):
        data = xlsx_bytes([
            ['LIST OF QUALIFICATIONS - RTC CALABARZON'],
            [None, None],
            ['No', 'Qualification'],
            [1, 'Driving NC II'],
            [2, 'Cookery NC II'],
        ])
        resp = self.client.post('/qualifications/import/', {'file': upload('titled.xlsx', data)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Qualification.objects.count(), 2)
        self.assertFalse(Qualification.objects.filter(name__in=['No', 'LIST OF QUALIFICATIONS - RTC CALABARZON']).exists())


class RecordImportTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_xlsx_records_create_everything(self):
        data = xlsx_bytes([
            ['No', 'Applicant', 'Reference', 'Qualification', 'Schedule', 'Time', 'Assessor', 'Status', 'Venue'],
            [1, 'Juan Dela Cruz', 'APP-1001', 'Electrical Installation and Maintenance NC II', '2026-12-12', '8:00 AM', 'Maria Santos', 'Competent', 'Assessment Room 1'],
            [2, 'Ana Reyes', 'APP-1002', 'Electrical Installation and Maintenance NC II', '12/12/2026', '8:00 AM', 'Maria Santos', 'Scheduled', 'Assessment Room 1'],
            [3, 'Mark Villanueva', 'APP-1003', 'Driving NC II', 'December 15, 2026', '9:00 AM', 'Jose Reyes', 'Passed', 'Driving Area'],
        ])
        resp = self.client.post('/records/import/', {'file': upload('records.xlsx', data), 'next': '/applicants/'})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Applicant.objects.count(), 3)
        self.assertEqual(AssessmentRecord.objects.count(), 3)
        self.assertEqual(Assessor.objects.count(), 2)
        self.assertEqual(AssessmentSchedule.objects.count(), 2)

        juan = AssessmentRecord.objects.get(applicant__reference_no='APP-1001')
        self.assertEqual(juan.status, 'competent')
        self.assertEqual(juan.qualification.name, 'Electrical Installation and Maintenance NC II')
        self.assertEqual(juan.schedule.assessment_date.isoformat(), '2026-12-12')
        self.assertEqual(juan.schedule.venue, 'Assessment Room 1')
        self.assertEqual(juan.schedule.assessor.full_name, 'Maria Santos')

        mark = AssessmentRecord.objects.get(applicant__reference_no='APP-1003')
        self.assertEqual(mark.status, 'competent')
        self.assertEqual(mark.schedule.assessment_date.isoformat(), '2026-12-15')

    def test_csv_records_import(self):
        data = csv_bytes(
            'No,Applicant,Reference,Qualification,Schedule,Time,Assessor,Status,Venue\n'
            '1,"Lea Mendoza","APP-2001","Bread and Pastry Production NC II","2026-12-20","10:00 AM","Maria Santos","For Compliance","Bakery Lab"\n'
        )
        resp = self.client.post('/records/import/', {'file': upload('records.csv', data)})
        self.assertEqual(resp.status_code, 302)
        rec = AssessmentRecord.objects.get(applicant__reference_no='APP-2001')
        self.assertEqual(rec.status, 'for_compliance')
        self.assertEqual(rec.schedule.venue, 'Bakery Lab')

    def test_semicolon_csv_records_import(self):
        data = csv_bytes(
            'No;Applicant;Reference;Qualification;Schedule;Assessor;Status\n'
            '1;Juan Cruz;APP-2101;Driving NC II;2026-12-21;Jose Reyes;Scheduled\n'
        )
        resp = self.client.post('/records/import/', {'file': upload('records-semi.csv', data)})
        self.assertEqual(resp.status_code, 302)
        rec = AssessmentRecord.objects.get(applicant__reference_no='APP-2101')
        self.assertEqual(rec.status, 'scheduled')

    @unittest.skipIf(xlwt is None, 'xlwt is only needed to build .xls test fixtures')
    def test_xls_records_import(self):
        data = xls_bytes([
            ['No', 'Applicant', 'Reference', 'Qualification', 'Schedule', 'Time', 'Assessor', 'Status', 'Venue'],
            [1, 'Ana Lopez', 'APP-2201', 'Driving NC II', '2026-12-22', '8:00 AM', 'Jose Reyes', 'Competent', 'Driving Area'],
        ])
        resp = self.client.post('/records/import/', {'file': upload('records.xls', data)})
        self.assertEqual(resp.status_code, 302)
        rec = AssessmentRecord.objects.get(applicant__reference_no='APP-2201')
        self.assertEqual(rec.status, 'competent')
        self.assertEqual(rec.schedule.assessment_date.isoformat(), '2026-12-22')

    def test_qualification_only_file_auto_routes(self):
        data = xlsx_bytes([
            ['No', 'Qualification'],
            [1, 'Driving NC II'],
            [2, 'Cookery NC II'],
        ])
        resp = self.client.post('/records/import/', {'file': upload('quals.xlsx', data)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Qualification.objects.count(), 2)
        self.assertEqual(AssessmentRecord.objects.count(), 0)

    def test_qualification_only_file_with_title_auto_routes(self):
        data = xlsx_bytes([
            ['TESDA RTC-CALABARZON QUALIFICATIONS'],
            ['No', 'Qualification'],
            [1, 'Driving NC II'],
        ])
        resp = self.client.post('/records/import/', {'file': upload('quals-titled.xlsx', data)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Qualification.objects.count(), 1)
        self.assertTrue(Qualification.objects.filter(name='Driving NC II').exists())

    def test_records_with_title_and_blank_rows(self):
        data = xlsx_bytes([
            ['ASSESSMENT RECORDS'],
            [None, None],
            ['No', 'Applicant', 'Reference', 'Qualification', 'Schedule', 'Assessor', 'Status'],
            [1, 'Juan Cruz', 'APP-6001', 'Driving NC II', '2026-12-24', 'Jose Reyes', 'Scheduled'],
        ])
        resp = self.client.post('/records/import/', {'file': upload('records-titled.xlsx', data)})
        self.assertEqual(resp.status_code, 302)
        rec = AssessmentRecord.objects.get(applicant__reference_no='APP-6001')
        self.assertEqual(rec.qualification.name, 'Driving NC II')
        self.assertEqual(rec.schedule.assessment_date.isoformat(), '2026-12-24')

    def test_status_variants(self):
        rows = [['Applicant', 'Qualification', 'Status']]
        cases = {
            'Juan A': ('Cookery NC II', 'Not Yet Competent'),
            'Juan B': ('Cookery NC II', 'No Show'),
            'Juan C': ('Cookery NC II', 'Ongoing'),
            'Juan D': ('Cookery NC II', 'Cancelled'),
            'Juan E': ('Cookery NC II', 'For Admission'),
        }
        for name, (qual, status) in cases.items():
            rows.append([name, qual, status])
        self.client.post('/records/import/', {'file': upload('statuses.xlsx', xlsx_bytes(rows))})
        got = {r.applicant.full_name: r.status for r in AssessmentRecord.objects.all()}
        self.assertEqual(got['Juan A'], 'not_yet_competent')
        self.assertEqual(got['Juan B'], 'no_show')
        self.assertEqual(got['Juan C'], 'ongoing')
        self.assertEqual(got['Juan D'], 'cancelled')
        self.assertEqual(got['Juan E'], 'scheduled')

    def test_reimport_same_sheet_does_not_duplicate(self):
        data = xlsx_bytes([
            ['Applicant', 'Reference', 'Qualification', 'Schedule', 'Assessor', 'Status'],
            ['Juan Dela Cruz', 'APP-3001', 'Driving NC II', '2026-12-15', 'Jose Reyes', 'Scheduled'],
        ])
        self.client.post('/records/import/', {'file': upload('records.xlsx', data)})
        self.client.post('/records/import/', {'file': upload('records.xlsx', data)})
        self.assertEqual(Applicant.objects.count(), 1)
        self.assertEqual(AssessmentRecord.objects.count(), 1)

    def test_missing_qualification_row_is_skipped(self):
        data = xlsx_bytes([
            ['Applicant', 'Reference', 'Qualification', 'Status'],
            ['No Qual', 'APP-4001', '', 'Scheduled'],
        ])
        resp = self.client.post('/records/import/', {'file': upload('bad.xlsx', data)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(AssessmentRecord.objects.count(), 0)

    def test_time_column_sets_start_time(self):
        data = xlsx_bytes([
            ['Applicant', 'Reference', 'Qualification', 'Schedule', 'Time', 'Assessor', 'Status'],
            ['Juan Cruz', 'APP-5001', 'Driving NC II', '2026-12-21', '8:00 AM', 'Jose Reyes', 'Scheduled'],
        ])
        self.client.post('/records/import/', {'file': upload('time.xlsx', data)})
        rec = AssessmentRecord.objects.get(applicant__reference_no='APP-5001')
        self.assertEqual(rec.schedule.start_time.strftime('%H:%M'), '08:00')

    def test_missing_assessor_still_keeps_schedule_date(self):
        data = xlsx_bytes([
            ['Applicant', 'Reference', 'Qualification', 'Schedule', 'Venue', 'Status'],
            ['Ana Cruz', 'APP-5002', 'Driving NC II', '2026-12-23', 'Driving Area', 'Scheduled'],
        ])
        self.client.post('/records/import/', {'file': upload('no-assessor.xlsx', data)})
        rec = AssessmentRecord.objects.get(applicant__reference_no='APP-5002')
        self.assertIsNotNone(rec.schedule)
        self.assertEqual(rec.schedule.assessment_date.isoformat(), '2026-12-23')
        self.assertEqual(rec.schedule.assessor.full_name, 'Unassigned')
        self.assertEqual(rec.schedule.venue, 'Driving Area')

    def test_invalid_file_shows_error_not_500(self):
        resp = self.client.post('/records/import/', {'file': upload('legacy.xls', b'not really a spreadsheet')})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(AssessmentRecord.objects.count(), 0)

    def test_empty_file_shows_error_not_500(self):
        resp = self.client.post('/records/import/', {'file': upload('empty.xlsx', xlsx_bytes([]))})
        self.assertEqual(resp.status_code, 302)
