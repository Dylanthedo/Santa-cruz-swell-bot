"""Local previews only. No credentials, transport or background sender."""

from .evaluate import Result
from .models import Status


def preview(previous: Status | None, result: Result) -> str | None:
    current = result.status
    if previous == current or Status.FAVORABLE not in (previous, current):
        return None
    summary = {
        Status.FAVORABLE: "Personal preferences met",
        Status.UNKNOWN: "Evidence incomplete or window underway",
        Status.NOT_IDEAL: "Conditions exceed preferences",
        Status.BLOCKED: "Marine hazard detected",
    }[current]
    return f"{result.window} | {current.value} | {summary}. No guarantee of boating safety."
