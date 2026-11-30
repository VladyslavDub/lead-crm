"""CSV import in two steps: preview (parse + validate + find duplicates), then confirm.

Columns (header row, case-insensitive, a few aliases accepted):
  name (required), email, phone, company, notes. Each row needs an email or a phone.
"""

import csv
import io

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from .models import LeadImport
from .services import find_duplicate, ingest_lead, normalize_email, normalize_phone

COLUMN_ALIASES = {
    "name": {"name", "full name", "full_name", "contact", "contact name"},
    "email": {"email", "e-mail", "email address", "mail"},
    "phone": {"phone", "phone number", "telephone", "tel", "mobile"},
    "company": {"company", "company name", "organization", "organisation"},
    "notes": {"notes", "note", "comment", "comments", "message"},
}
REQUIRED_COLUMNS = {"name"}
FIELD_LIMITS = {"name": 200, "email": 254, "phone": 32, "company": 200, "notes": 5000}

ROW_NEW = "new"
ROW_DUPLICATE_EXISTING = "duplicate_existing"
ROW_DUPLICATE_IN_FILE = "duplicate_in_file"
ROW_ERROR = "error"


class ImportFileError(Exception):
    """The file as a whole cannot be imported (encoding, header, size)."""


def decode(raw):
    for encoding in ("utf-8-sig", "cp1251", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ImportFileError("Could not read the file: unsupported text encoding.")


def map_header(header):
    mapping = {}
    unknown = []
    for index, column in enumerate(header):
        key = (column or "").strip().lower()
        field = next((f for f, aliases in COLUMN_ALIASES.items() if key in aliases), None)
        if field and field not in mapping:
            mapping[field] = index
        elif key:
            unknown.append(column.strip())
    missing = REQUIRED_COLUMNS - mapping.keys()
    if missing:
        raise ImportFileError(f"Missing required column(s): {', '.join(sorted(missing))}.")
    if "email" not in mapping and "phone" not in mapping:
        raise ImportFileError("The file needs an 'email' or a 'phone' column.")
    return mapping, unknown


def validate_row(values):
    errors = []
    if not values["name"]:
        errors.append("Name is empty.")
    if values["email"]:
        try:
            validate_email(values["email"])
        except ValidationError:
            errors.append(f"Invalid email: {values['email']}")
    if values["phone"] and not normalize_phone(values["phone"]):
        errors.append(f"Invalid phone: {values['phone']}")
    if not values["email"] and not values["phone"]:
        errors.append("Email or phone is required.")
    for field, limit in FIELD_LIMITS.items():
        if len(values[field]) > limit:
            errors.append(f"{field.capitalize()} is longer than {limit} characters.")
    return errors


def build_preview(raw, file_name, user, source=None):
    """Parse the uploaded bytes and save a LeadImport in 'preview' status with a row-level report."""
    if len(raw) > settings.CSV_IMPORT_MAX_BYTES:
        raise ImportFileError(
            f"File is too large (max {settings.CSV_IMPORT_MAX_BYTES // 1024} KB)."
        )
    text = decode(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, None)
    if not header:
        raise ImportFileError("The file is empty.")
    mapping, unknown = map_header(header)

    rows = []
    seen_emails = {}
    seen_phones = {}
    for line_no, record in enumerate(reader, start=2):
        if not any(cell.strip() for cell in record):
            continue
        if len(rows) >= settings.CSV_IMPORT_MAX_ROWS:
            raise ImportFileError(f"Too many rows (max {settings.CSV_IMPORT_MAX_ROWS}).")
        values = {
            field: (record[mapping[field]].strip() if field in mapping and mapping[field] < len(record) else "")
            for field in COLUMN_ALIASES
        }
        values["email"] = normalize_email(values["email"])
        row = {"row": line_no, "data": values, "errors": validate_row(values)}

        if row["errors"]:
            row["status"] = ROW_ERROR
        else:
            email_key = values["email"]
            phone_key = "" if email_key else normalize_phone(values["phone"])
            first_seen = seen_emails.get(email_key) if email_key else seen_phones.get(phone_key)
            existing = find_duplicate(values["email"], values["phone"])
            if existing:
                row["status"] = ROW_DUPLICATE_EXISTING
                row["existing_lead_id"] = existing.pk
                row["existing_lead_name"] = existing.name
            elif first_seen:
                row["status"] = ROW_DUPLICATE_IN_FILE
                row["first_row"] = first_seen
            else:
                row["status"] = ROW_NEW
            if email_key:
                seen_emails.setdefault(email_key, line_no)
            elif phone_key:
                seen_phones.setdefault(phone_key, line_no)
        rows.append(row)

    counts = {s: sum(1 for r in rows if r["status"] == s) for s in (ROW_NEW, ROW_DUPLICATE_EXISTING, ROW_DUPLICATE_IN_FILE, ROW_ERROR)}
    return LeadImport.objects.create(
        file_name=file_name[:255],
        uploaded_by=user,
        source=source,
        rows=rows,
        total_rows=len(rows),
        new_count=counts[ROW_NEW],
        duplicate_count=counts[ROW_DUPLICATE_EXISTING] + counts[ROW_DUPLICATE_IN_FILE],
        error_count=counts[ROW_ERROR],
        error="; ".join(f"Ignored unknown column: {c}" for c in unknown),
    )


def run_import(import_id):
    """Create leads from a confirmed preview. All-or-nothing: a crash rolls the whole import back.

    Duplicates are re-checked at this moment (the data may have changed since the preview)
    and go through the same intake rule as the API: no new lead, a history entry on the existing one.
    Rows with errors are skipped. Per-lead notification rules are not fired for bulk imports.
    """
    with transaction.atomic():
        lead_import = LeadImport.objects.select_for_update().get(pk=import_id)
        if lead_import.status == LeadImport.Status.COMPLETED:
            return lead_import
        created = skipped = 0
        for row in lead_import.rows:
            if row["status"] == ROW_ERROR:
                continue
            result = ingest_lead(
                row["data"],
                source=lead_import.source,
                actor=lead_import.uploaded_by,
                channel=f"CSV import #{lead_import.pk} (row {row['row']})",
                run_automations=False,
            )
            if result.created:
                created += 1
            else:
                skipped += 1
        lead_import.created_count = created
        lead_import.skipped_count = skipped
        lead_import.status = LeadImport.Status.COMPLETED
        lead_import.finished_at = timezone.now()
        lead_import.save()
    return lead_import


def mark_failed(import_id, error):
    LeadImport.objects.filter(pk=import_id).update(
        status=LeadImport.Status.FAILED, error=error, finished_at=timezone.now()
    )
