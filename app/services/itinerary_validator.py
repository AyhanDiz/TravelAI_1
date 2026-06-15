from __future__ import annotations

from app.models.itinerary import Itinerary, ValidationIssue, ValidationResult
from app.models.user_profile import UserProfile


def validate_itinerary_rules(
    itinerary: Itinerary,
    budget: float,
    weather: dict,
    profile: UserProfile | None = None,
) -> ValidationResult:
    issues: list[ValidationIssue] = []

    if itinerary.total_cost > budget:
        issues.append(
            ValidationIssue(
                severity="error",
                issue_type="budget",
                message=f"Plan kostet {itinerary.total_cost:g} EUR und liegt ueber dem Budget von {budget:g} EUR.",
            )
        )

    rainy_days = _rainy_days(weather)
    for day in itinerary.days:
        if day.day in rainy_days:
            for activity in day.activities:
                if not activity.indoor:
                    issues.append(
                        ValidationIssue(
                            severity="warning",
                            issue_type="weather",
                            day=day.day,
                            activity=activity.name,
                            message="Outdoor-Aktivitaet an einem Tag mit hohem Regenrisiko.",
                        )
                    )

        if profile and profile.travel_style == "relaxed" and day.total_duration_hours > 6:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    issue_type="pacing",
                    day=day.day,
                    message="Der Tag ist fuer einen entspannten Reisestil zu voll.",
                )
            )

        if profile:
            for activity in day.activities:
                if _activity_conflicts_with_avoid(activity, profile.avoid):
                    issues.append(
                        ValidationIssue(
                            severity="error",
                            issue_type="avoid",
                            day=day.day,
                            activity=activity.name,
                            message="Aktivitaet widerspricht einer Meiden-Praeferenz.",
                        )
                    )

    for day in itinerary.days:
        if not day.activities:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    issue_type="empty_day",
                    day=day.day,
                    message="Fuer diesen Tag wurden keine Aktivitaeten geplant.",
                )
            )

    error_count = sum(1 for issue in issues if issue.severity == "error")
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    return ValidationResult(
        ok=not issues,
        issues=issues,
        error_count=error_count,
        warning_count=warning_count,
    )


def _rainy_days(weather: dict) -> set[int]:
    rainy: set[int] = set()
    for index, day in enumerate(weather.get("forecast", []), start=1):
        if day.get("is_rainy"):
            rainy.add(index)
    return rainy


def _activity_conflicts_with_avoid(activity, avoid: list[str]) -> bool:
    if not avoid:
        return False
    haystack = f"{activity.name} {activity.category} {activity.description}".lower()
    for item in avoid:
        normalized = item.strip().lower()
        if not normalized:
            continue
        if normalized in haystack:
            return True
        if normalized in {"food", "restaurants", "cafes"} and activity.category == "food":
            return True
        if normalized in {"museums", "museum"} and "museum" in haystack:
            return True
        if normalized in {"nightlife", "clubs"} and activity.category == "nightlife":
            return True
    return False

