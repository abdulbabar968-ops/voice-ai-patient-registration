"""Shared patient demographic field definitions and reference sets."""

REQUIRED_FIELDS: tuple[str, ...] = (
    "first_name",
    "last_name",
    "date_of_birth",
    "sex",
    "phone_number",
    "address_line_1",
    "city",
    "state",
    "zip_code",
)

OPTIONAL_FIELDS: tuple[str, ...] = (
    "email",
    "address_line_2",
    "insurance_provider",
    "insurance_member_id",
    "preferred_language",
    "emergency_contact_name",
    "emergency_contact_phone",
)

PATIENT_MUTABLE_FIELDS: tuple[str, ...] = (
    "first_name",
    "last_name",
    "date_of_birth",
    "sex",
    "phone_number",
    "email",
    "address_line_1",
    "address_line_2",
    "city",
    "state",
    "zip_code",
    "insurance_provider",
    "insurance_member_id",
    "preferred_language",
    "emergency_contact_name",
    "emergency_contact_phone",
)

PATIENT_AUTO_FIELDS: tuple[str, ...] = ("patient_id", "created_at", "updated_at")
PATIENT_ALL_FIELDS: tuple[str, ...] = (*PATIENT_MUTABLE_FIELDS, *PATIENT_AUTO_FIELDS)

SEX_VALUES: frozenset[str] = frozenset({
    "Male",
    "Female",
    "Other",
    "Decline to Answer",
})

US_STATES: frozenset[str] = frozenset({
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
    "DC",
})

FIELD_LABELS: dict[str, str] = {
    "first_name": "first name",
    "last_name": "last name",
    "date_of_birth": "date of birth",
    "sex": "sex",
    "phone_number": "phone number",
    "email": "email address",
    "address_line_1": "street address",
    "address_line_2": "apartment or suite",
    "city": "city",
    "state": "state",
    "zip_code": "ZIP code",
    "insurance_provider": "insurance provider",
    "insurance_member_id": "insurance member ID",
    "preferred_language": "preferred language",
    "emergency_contact_name": "emergency contact name",
    "emergency_contact_phone": "emergency contact phone number",
}
