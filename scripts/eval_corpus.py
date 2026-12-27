"""The invented project of the retrieval evals, and the search the factory does in it."""
from pathlib import Path

from domain.retrieval import SearchQuery
from infrastructure.local_ports import LocalPorts
from infrastructure.retrieval.files import project_files
from infrastructure.retrieval.project import chunk_file, open_index, reindex

FILES = {
    "AGENTS.md": """# Parcel lockers

A service that stores parcels in street lockers until the recipient collects them.

## Rules

Money is counted in whole cents. Times are timezone-aware UTC values.
""",
    "README.md": """# Parcel lockers

## Running

Start the service with `python -m api.handlers` and point the courier terminal at it.
""",
    "lockers/allocation.py": '''"""Which compartment takes a parcel."""

SIZES = ("small", "medium", "large")


def fits(compartment_size, parcel_size):
    """A parcel fits its own size or a larger compartment."""
    return SIZES.index(compartment_size) >= SIZES.index(parcel_size)


def assign_compartment(compartments, parcel_size):
    """The smallest free compartment that fits the parcel, or None when the locker is full."""
    free = [c for c in compartments if c.free and fits(c.size, parcel_size)]
    return min(free, key=lambda c: SIZES.index(c.size), default=None)
''',
    "lockers/codes.py": '''"""Pickup codes."""
import secrets

CODE_LENGTH = 6
MAX_WRONG_ENTRIES = 3


def generate_code():
    """A random numeric pickup code from a cryptographic source."""
    return "".join(secrets.choice("0123456789") for _ in range(CODE_LENGTH))


def is_locked(wrong_entries):
    """The compartment keypad locks after too many wrong entries."""
    return wrong_entries >= MAX_WRONG_ENTRIES
''',
    "lockers/notify.py": '''"""Messages to the recipient."""


def arrival_message(locker_name, code):
    """The text sent when the courier closes the compartment door."""
    return f"Your parcel is in locker {locker_name}. Pickup code: {code}"


def reminder_due(stored_hours):
    """One reminder goes out after a parcel has waited two days."""
    return stored_hours == 48
''',
    "billing/fees.py": '''"""What the recipient pays for keeping a parcel too long."""

FREE_DAYS = 3
DAILY_FEE_CENTS = 150
FEE_CAP_CENTS = 1500


def overdue_fee(stored_days):
    """The overdue storage fee in cents: nothing for the free days, then per day up to a cap."""
    charged = max(0, stored_days - FREE_DAYS)
    return min(charged * DAILY_FEE_CENTS, FEE_CAP_CENTS)
''',
    "billing/invoices.py": '''"""Invoices for courier companies."""


def monthly_invoice(deliveries, price_cents):
    """One line per courier company: the number of deliveries and the amount."""
    counts = {}
    for delivery in deliveries:
        counts[delivery.company] = counts.get(delivery.company, 0) + 1
    return {company: (count, count * price_cents) for company, count in counts.items()}
''',
    "storage/repository.py": '''"""Parcels on disk."""
import sqlite3


class ParcelRepository:
    def __init__(self, path):
        self.connection = sqlite3.connect(path)

    def save(self, parcel_id, compartment):
        """Remember which compartment holds the parcel."""
        with self.connection:
            self.connection.execute("INSERT INTO parcels VALUES (?, ?)", (parcel_id, compartment))

    def find(self, parcel_id):
        """The compartment of the parcel, or None."""
        row = self.connection.execute(
            "SELECT compartment FROM parcels WHERE id = ?", (parcel_id,)).fetchone()
        return row and row[0]
''',
    "api/handlers.py": '''"""Requests of the courier terminal and the recipient keypad."""


def drop_off(service, parcel):
    """The courier asks for a door to open."""
    return service.store(parcel)


def pick_up(service, code):
    """The recipient types the code at the keypad."""
    return service.release(code)
''',
    "docs/adr/0001-pickup-codes.md": """# ADR 1: single-use pickup codes

## Decision

A pickup code works once. It is destroyed when the compartment opens.

## Reason

A code forwarded in a chat must not open the compartment for the next parcel.
""",
    "docs/adr/0002-sqlite-storage.md": """# ADR 2: SQLite storage

## Decision

Each locker keeps its parcels in a local SQLite database.

## Reason

A locker must keep working when its network connection is down.
""",
    "docs/rules.md": """# Operating rules

## Parcels nobody collects

A parcel that stays longer than three days costs a daily fee. After fourteen days the courier
takes it back to the sender and the compartment is free again.

## Damaged compartments

A compartment with a broken door is marked out of service and gets no parcels.
""",
    "docs/operations.md": """# Operations

## Power loss

Doors stay locked without power. A technician opens them with the master key.
""",
    "tasks/007-overdue-fee.md": """# Task 007: charge late collectors

Type: Story

A recipient who leaves a box waiting beyond the grace period pays for each extra day,
never more than the maximum amount.
""",
}


def write_corpus(root):
    root = Path(root)
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def retrieve(case, project, embedder):
    """The chunk ids of `case`, a retrieval case of the dataset, best first."""
    if case.stage == "developer_context":
        # Through the developer's own port, so a change of its parameters shows here.
        fragments = LocalPorts(embedder=embedder)._repository_chunks(project,
                                                                     case.input["task_path"])
        ids = {(chunk.path, chunk.start_line, chunk.content): chunk.chunk_id
               for source in project_files(project) for chunk in chunk_file(source)}
        return [ids[item["path"], item["start_line"], item["content"]] for item in fragments]
    reindex(project, embedder)
    query = SearchQuery(case.input["query"], top_k=case.input["top_k"],
                        doc_types=frozenset(case.input.get("doc_types", ())),
                        component=case.input.get("component", ""))
    return [item.chunk_id for item in open_index(project, embedder).search(query)]
