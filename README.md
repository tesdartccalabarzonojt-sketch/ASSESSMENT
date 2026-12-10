# TESDA Assessment Center System (Django)

A separate, working Django system for managing an assessment center workflow (TESDA-style): qualifications, assessors, applicant registration, assessment scheduling, attendance/result recording, reports, and Excel/CSV import.

This project is a separate standalone system.

## Features
- Login-protected assessment staff/admin access (Django auth)
- Dashboard with KPIs, recent records, status breakdown, upcoming sessions
- **Qualifications master list**
  - Manual add/edit
  - **Import Excel/CSV** with columns: `No`, `Qualification`
- **Assessors master list** (accreditation/contact/qualified qualifications)
- **Applicants / Assessment records**
  - Register applicant (reference no., contact, qualification, new/reassessment, requirements notes)
  - Search/filter by name/ref/qualification/status
  - Update attendance and result (Competent / Not Yet Competent / For Compliance / etc.)
- **Assessment schedules/sessions**
  - Create schedule (qualification, assessor, date/time, venue, capacity, status)
  - Assign applicants to session (capacity check)
  - Session roster with result recording
- **Reports**
  - Filter by qualification/status/date/search
  - Status totals and per-qualification summary
  - Printable report view
- **Excel/CSV import**
  - Qualifications import: `No`, `Qualification`
  - Records import: `Applicant Name`, `Reference No`, `Qualification`, `Schedule`, `Time`, `Assessor`, `Status` (flexible headers)
- **Activity log** (sign-in, create/import/update actions)

## Tech
- Python / Django 5
- SQLite (local, works out of the box)
- `openpyxl` for Excel import

## Setup (Windows / PowerShell)
```powershell
cd "assessment_system"
python -m pip install django openpyxl
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open: http://127.0.0.1:8000/

## Default test admin (already created in this workspace DB)
- Username: `admin`
- Password: `admin12345`

(Change/remove this for real use.)

## Excel import formats
### Qualifications (your file format)
| No | Qualification |
|---:|---|
| 1 | Electrical Installation and Maintenance NC II |

### Assessment records (optional)
Columns supported (flexible names): `Applicant Name`, `Reference No`, `Qualification`, `Schedule/Date`, `Time`, `Assessor`, `Status/Result`.

## Notes
- Imported data and records are stored in the local SQLite database (`db.sqlite3`).
- This is a full working local system foundation; it can be extended with role permissions, PDF certificates, email/SMS notifications, and Firestore/PostgreSQL deployment.
