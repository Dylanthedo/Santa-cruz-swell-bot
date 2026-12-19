"""Read one archived assessment without recalculating decisions."""

import json
from typing import Never

from .evaluate import Result
from .normalize import instant


def _reject_constant(_literal: str) -> Never:
    raise ValueError("Invalid JSON number")


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Ambiguous archive fields")
    return fields


def strict_json(raw: str) -> object:
    """Reject duplicate keys and non-JSON constants before validating archive data."""
    return json.loads(
        raw, object_pairs_hook=_unique_fields, parse_constant=_reject_constant
    )


def archived_assessment(
    parent: str,
    stamp: str,
    location: str,
    window: str,
    start: str,
    end: str,
    status: str,
    raw: str,
) -> Result:
    if (
        not isinstance(parent, str)
        or not parent.strip()
        or location != parent
        or not isinstance(window, str)
        or not window.strip()
    ):
        raise ValueError("Invalid assessment key")
    instant(stamp)
    left, right = instant(start), instant(end)
    details = strict_json(raw)
    if (
        not isinstance(details, dict)
        or left >= right
        or instant(details["start"]) != left
        or instant(details["end"]) != right
    ):
        raise ValueError("Invalid assessment bounds")
    result = Result.model_validate(details)
    if result.status != status or result.window != window:
        raise ValueError("Inconsistent assessment")
    return result
