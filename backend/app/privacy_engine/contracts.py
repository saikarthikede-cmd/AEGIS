"""Detection contracts and result types.

Findings store *locations and categories*, never raw matched values. The matched
text is available transiently (``match``) so redaction/tokenization can operate,
but it must not be persisted or logged.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Category(str, Enum):
    """Stable detection categories."""

    PRIVATE_KEY = "private_key"
    API_KEY = "api_key"
    AWS_ACCESS_KEY = "aws_access_key"
    BEARER_TOKEN = "bearer_token"
    GITHUB_TOKEN = "github_token"
    SLACK_TOKEN = "slack_token"
    JWT = "jwt"
    CONNECTION_STRING = "connection_string"
    PASSWORD_ASSIGNMENT = "password_assignment"
    EMAIL = "email"
    PHONE = "phone"
    IPV4_PRIVATE = "ipv4_private"
    PERSON = "person"
    ORGANIZATION = "organization"
    DATE = "date"
    CREDIT_CARD = "credit_card"
    IBAN = "iban"
    SSN = "ssn"
    HIGH_ENTROPY_SECRET = "high_entropy_secret"
    # A guess: a secret-looking value near a credential word. Reversible.
    POSSIBLE_SECRET = "possible_secret"
    # Indian identifiers and the application-scoped company word list (v1.2).
    AADHAAR = "aadhaar"
    PAN = "pan"
    BANK_ACCOUNT = "bank_account"
    UPI_ID = "upi_id"
    GSTIN = "gstin"
    IFSC = "ifsc"
    IPV4_PUBLIC = "ipv4_public"
    COMPANY_TERM = "company_term"
    USER_MARKED = "user_marked"


# Categories that must never be transmitted in any form.
SECRET_CATEGORIES: frozenset[Category] = frozenset(
    {
        Category.PRIVATE_KEY,
        Category.API_KEY,
        Category.AWS_ACCESS_KEY,
        Category.BEARER_TOKEN,
        Category.GITHUB_TOKEN,
        Category.SLACK_TOKEN,
        Category.JWT,
        Category.CONNECTION_STRING,
        Category.PASSWORD_ASSIGNMENT,
        Category.HIGH_ENTROPY_SECRET,
        Category.CREDIT_CARD,
        Category.IBAN,
        Category.SSN,
        # v1.2: Indian identifiers that must never be transmitted in any form.
        Category.AADHAAR,
        Category.PAN,
        Category.BANK_ACCOUNT,
        Category.UPI_ID,
    }
)

# PII categories where local correlation may be useful. These are *tokenized*
# (reversibly, with an encrypted local mapping) rather than destroyed, so the
# same value maps to the same local token across a workspace.
REVERSIBLE_CATEGORIES: frozenset[Category] = frozenset(
    {
        Category.EMAIL,
        Category.PHONE,
        Category.IPV4_PRIVATE,
        Category.PERSON,
        Category.ORGANIZATION,
        Category.DATE,
        # v1.2: reversible by owner decision (masked/tokenized, never sent raw).
        Category.GSTIN,
        Category.IFSC,
        Category.IPV4_PUBLIC,
        Category.COMPANY_TERM,
        Category.USER_MARKED,
        Category.POSSIBLE_SECRET,
    }
)


@dataclass(frozen=True)
class Finding:
    """One detected span. ``match`` is transient and must not be persisted."""

    category: Category
    start: int
    end: int
    detector: str
    confidence: float
    line: int
    match: str


@dataclass(frozen=True)
class DetectionReport:
    """Aggregate detection result for a text body."""

    findings: tuple[Finding, ...]
    by_category: dict[str, int]

    @property
    def has_secrets(self) -> bool:
        return any(f.category in SECRET_CATEGORIES for f in self.findings)


def report_blob_id(document_id: str) -> str:
    """Deterministic blob identifier for a document's privacy report."""
    return f"privacy:{document_id}:report:v1"


def tokenmap_blob_id() -> str:
    """Workspace-scoped encrypted token map (one per workspace)."""
    return "privacy:tokenmap:v1"


def sanitized_blob_id(document_id: str) -> str:
    """Deterministic blob identifier for a document's sanitization record."""
    return f"privacy:{document_id}:sanitized:v1"
