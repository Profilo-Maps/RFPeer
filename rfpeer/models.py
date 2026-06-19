from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Any, Dict, Optional


def _parse_date(date_str: str) -> Optional[date]:
    """Parse date string supporting multiple formats.

    Supports:
    - ISO format: YYYY-MM-DD
    - US format: MM/DD/YYYY
    - Long format: Month DD, YYYY
    - Returns None for empty strings
    """
    if not date_str or date_str.strip() == "":
        return None

    date_str = date_str.strip()

    # List of format patterns to try
    formats = [
        "%Y-%m-%d",           # ISO format: 2026-03-18
        "%m/%d/%Y",           # US format: 03/18/2026
        "%B %d, %Y",          # Long format: March 18, 2026
        "%b %d, %Y",          # Short format: Mar 18, 2026
        "%Y/%m/%d",           # Alternative: 2026/03/18
        "%d-%m-%Y",           # EU format: 18-03-2026
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue

    # If no format matched, raise an error
    raise ValueError(f"Unable to parse date: {date_str}")


@dataclass
class Opportunity:
    """Core data structure for RFP/Grant opportunities.

    Represents a single opportunity from any source (federal, state, local,
    or grant database). Used throughout Phase 1 (scraping) and Phase 2 (evaluation).
    """
    source_id: str
    jurisdiction: str
    opportunity_id: str
    title: str
    description: str
    issuing_body: str
    opportunity_type: str
    status: str
    open_date: str
    close_date: str
    url: str
    raw_data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Opportunity":
        return cls(**data)

    def is_expired(self) -> bool:
        """Check if the opportunity has already closed.

        Returns:
            bool: True if close_date is in the past, False otherwise
        """
        if not self.close_date:
            return False

        try:
            close = _parse_date(self.close_date)
            if close is None:
                return False
            return close < date.today()
        except ValueError:
            return False

    def days_until_close(self) -> Optional[int]:
        """Calculate days remaining until close date.

        Returns:
            int: Number of days until close, or None if date cannot be parsed
        """
        if not self.close_date:
            return None

        try:
            close = _parse_date(self.close_date)
            if close is None:
                return None
            delta = close - date.today()
            return delta.days
        except ValueError:
            return None

    def urgency(self) -> str:
        """Determine urgency level based on days until close.

        Returns:
            str: One of "HIGH" (<= 7 days), "MEDIUM" (8-30 days),
                 "LOW" (31+ days), "EXPIRED", or "UNKNOWN"
        """
        if self.is_expired():
            return "EXPIRED"

        days = self.days_until_close()

        if days is None:
            return "UNKNOWN"

        if days <= 7:
            return "HIGH"
        elif days <= 30:
            return "MEDIUM"
        else:
            return "LOW"
