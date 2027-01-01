"""Optional idempotent seed data (2 synthetic demo patient records)."""
from pathlib import Path
import uuid

from app.core.constants import PATIENT_ALL_FIELDS
from app.core.logging import log_event
from app.db.connection import get_db_connection, utc_now

DEMO_PATIENTS = (
    {
        "first_name": "Elena",
        "last_name": "Vargas",
        "date_of_birth": "03/15/1990",
        "sex": "Female",
        "phone_number": "4155550148",
        "email": "elena.vargas@example.com",
        "address_line_1": "245 Mission Street",
        "address_line_2": "Apt 4B",
        "city": "San Francisco",
        "state": "CA",
        "zip_code": "94105",
        "insurance_provider": "Blue Shield Demo",
        "insurance_member_id": "BS9920148",
        "preferred_language": "English",
        "emergency_contact_name": "Carlos Vargas",
        "emergency_contact_phone": "4155550199",
    },
    {
        "first_name": "Marcus",
        "last_name": "Bennett",
        "date_of_birth": "09/22/1978",
        "sex": "Male",
        "phone_number": "3125550172",
        "email": None,
        "address_line_1": "810 North Michigan Avenue",
        "address_line_2": None,
        "city": "Chicago",
        "state": "IL",
        "zip_code": "60611",
        "insurance_provider": None,
        "insurance_member_id": None,
        "preferred_language": "English",
        "emergency_contact_name": None,
        "emergency_contact_phone": None,
    },
)


def seed_demo_patients(db_path: Path | None = None) -> int:
    """Insert synthetic demo patients only if the patients table is empty."""
    with get_db_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
        if count > 0:
            return 0

        now = utc_now()
        cols = ", ".join(PATIENT_ALL_FIELDS)
        placeholders = ", ".join("?" for _ in PATIENT_ALL_FIELDS)
        inserted = 0
        for sample in DEMO_PATIENTS:
            record = {
                **sample,
                "patient_id": str(uuid.uuid4()),
                "created_at": now,
                "updated_at": now,
            }
            conn.execute(
                f"INSERT INTO patients ({cols}) VALUES ({placeholders})",
                tuple(record[col] for col in PATIENT_ALL_FIELDS),
            )
            inserted += 1

    log_event("demo_patients_seeded", count=inserted)
    return inserted


if __name__ == "__main__":
    from app.db.schema import init_db

    init_db()
    added = seed_demo_patients()
    print(f"Seeded {added} demo patient(s).")
