from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

TASK_STATUSES = ("Not started", "In progress", "Blocked", "Done", "Cancelled", "Deprioritised")
PRIORITIES = ("Critical", "High", "Medium", "Low")
BUDGET_STATUSES = (
    "Not started", "Requested quote", "Supplier selected", "Contracted", "Invoiced",
    "Paid/Received", "Cancelled",
)
SPONSOR_STAGES = (
    "Not contacted", "Intro requested", "Contacted", "Meeting booked", "Proposal sent",
    "Negotiation", "Decision pending", "Contracted", "Declined",
)
DECISION_STATUSES = ("Open", "In discussion", "Decided", "Blocked")
MAX_ID = 2**63 - 1


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = "text"
    choices: tuple[str, ...] = ()
    required: bool = False


OWNERS = Field("owner_ids", "Owners", "owners")
NOTES = Field("notes", "Notes", "long")
TITLE = Field("title", "Task", required=True)
TASK_FIELDS = (
    Field("week", "Week"),
    Field("week_dates", "Week dates"),
    Field("workstream", "Workstream"),
    Field("due", "Due date", "date"),
    Field("priority", "Priority", "choice", PRIORITIES),
    OWNERS,
    Field("status", "Status", "choice", TASK_STATUSES),
    NOTES,
)

# Insertion order controls the form order and the order of overview settings.
FIELDS = {
    "weekly": (TITLE, Field("action", "Action and acceptance criteria", "long"), *TASK_FIELDS),
    "post": (TITLE, Field("action", "Definition of done", "long"), *TASK_FIELDS),
    "tickets": (
        Field("title", "Week", required=True),
        Field("date", "Checkpoint date", "date"),
        Field("target", "Minimum paid target", "count"),
        Field("paid", "Actual paid cumulative", "count"),
        Field("students", "Actual free students", "count"),
        Field("complimentary", "Media / other complimentary", "count"),
        Field("response", "Decision / response", "long"),
        NOTES,
    ),
    "budget": (
        Field("title", "Line item", required=True),
        Field("type", "Type", "choice", ("Income", "Expense"), required=True),
        Field("category", "Category"),
        Field("planned", "Budget (€)", "money"),
        Field("actual", "Actual paid / received (€)", "money"),
        Field("due", "Invoice / due", "date"),
        OWNERS,
        Field("status", "Status", "choice", BUDGET_STATUSES),
        NOTES,
    ),
    "sponsors": (
        Field("title", "Company", required=True),
        Field("industry", "Industry"),
        Field("source", "Lead source"),
        Field("contact", "Contact / title"),
        Field("channel", "Email / channel"),
        Field("proposal", "Package / proposal", "long"),
        Field("potential", "Cash potential (€)", "money"),
        Field("stage", "Stage", "choice", SPONSOR_STAGES),
        Field("follow_up", "Next follow-up", "date"),
        OWNERS,
        Field("notes", "Booth / notes", "long"),
    ),
    "speakers": (
        Field("title", "Slot / speaker", required=True),
        Field("source", "Source"),
        Field("announced", "Announced?", "choice", ("Yes", "No")),
        Field("participation", "Participation"),
        Field("topic", "Talk topic / title"),
        Field("photo", "Photo"),
        Field("bio", "Bio", "long"),
        Field("slides", "Slides"),
        Field("travel", "Arrival / travel"),
        Field("contact", "Contact"),
        OWNERS,
        Field("due", "Next deadline", "date"),
        NOTES,
    ),
    "decisions": (
        Field("title", "Decision / approval", required=True),
        Field("due", "Due date", "date"),
        Field("recommended", "Recommended default", "long"),
        Field("dependency", "Dependency", "long"),
        OWNERS,
        Field("status", "Status", "choice", DECISION_STATUSES),
        Field("outcome", "Decision taken", "long"),
        Field("follow_up", "Follow-up", "long"),
    ),
    "targets": (
        Field("attendees_min", "Minimum attendees", "count"),
        Field("attendees_stretch", "Stretch attendees", "count"),
        Field("student_allocation", "Student pass allocation", "count"),
        Field("paid_min", "Minimum paid attendance", "count"),
        Field("paid_stretch", "Stretch paid attendance", "count"),
    ),
    "meeting": (Field("title", "Agenda item", "long", required=True), Field("minutes", "Minutes", "count")),
    "assumptions": (Field("title", "Note or assumption", "long", required=True),),
    "ticket_notes": (Field("title", "Ticket planning note", "long", required=True),),
}


def clean_field(field: Field, value: Any) -> Any:
    if field.kind == "owners":
        if value is None:
            return []
        if not isinstance(value, list) or any(type(owner) is not int or not 1 <= owner <= MAX_ID for owner in value):
            raise ValueError(f"{field.label} must be a list of owner IDs.")
        return list(dict.fromkeys(value))
    if value is None or value == "":
        if field.required:
            raise ValueError(f"Enter {field.label.lower()}.")
        return None
    if field.kind == "count":
        if type(value) is not int or not 0 <= value <= 2**31 - 1:
            raise ValueError(f"{field.label} must be a non-negative whole number.")
        return value
    if field.kind == "money":
        try:
            if type(value) not in (str, int, float):
                raise ValueError
            amount = Decimal(str(value))
            if amount.is_finite() and abs(amount) < 10**12 and amount == amount.quantize(Decimal("0.01")):
                return f"{amount or Decimal(0):.2f}"
        except (InvalidOperation, ValueError):
            pass
        raise ValueError(f"{field.label} must be an amount with at most two decimal places.")
    if not isinstance(value, str) or not value.strip() or len(value) > 10_000:
        raise ValueError(f"Enter valid text for {field.label.lower()} (up to 10,000 characters).")
    if field.kind == "date":
        try:
            if date.fromisoformat(value).isoformat() == value:
                return value
        except ValueError:
            pass
        raise ValueError(f"{field.label} must be a date in YYYY-MM-DD format.")
    if field.choices and value not in field.choices:
        raise ValueError(f"Choose an option for {field.label.lower()}.")
    return value


def clean_record(area: str, data: dict, owner_ids: set[int]) -> dict:
    fields = FIELDS[area]
    if data.keys() - {field.key for field in fields}:
        raise ValueError("The record has an unknown field.")
    cleaned = {field.key: clean_field(field, data.get(field.key)) for field in fields}
    if set(cleaned.get("owner_ids", ())) - owner_ids:
        raise ValueError("Select owners from the owner list.")
    return cleaned
