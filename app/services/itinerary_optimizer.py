from __future__ import annotations

from app.models.activity import Activity
from app.models.itinerary import Itinerary, ItineraryDay, ValidationResult
from app.models.user_profile import UserProfile


def optimize_itinerary_rules(
    itinerary: Itinerary,
    validation: ValidationResult,
    alternatives: list[Activity],
    budget: float,
    weather: dict,
    profile: UserProfile | None = None,
) -> Itinerary:
    days: list[ItineraryDay] = []
    used_names: set[str] = set()
    rainy_days = _rainy_days(weather)

    for day in itinerary.days:
        activities = list(day.activities)
        if profile:
            activities = [activity for activity in activities if not _activity_conflicts_with_avoid(activity, profile.avoid)]

        if day.day in rainy_days:
            activities = [
                activity if activity.indoor else _replacement_activity(alternatives, used_names, indoor=True) or activity
                for activity in activities
            ]

        if profile and profile.travel_style == "relaxed":
            activities = activities[:2]

        unique_activities: list[Activity] = []
        for activity in activities:
            key = activity.name.strip().lower()
            if key in used_names:
                continue
            unique_activities.append(activity)
            used_names.add(key)

        if not unique_activities:
            replacement = _replacement_activity(alternatives, used_names, indoor=day.day in rainy_days)
            if replacement:
                unique_activities.append(replacement)
                used_names.add(replacement.name.strip().lower())

        days.append(ItineraryDay(day=day.day, activities=unique_activities, notes=list(day.notes)))

    optimized = Itinerary(destination=itinerary.destination, days=days, currency=itinerary.currency)
    if optimized.total_cost > budget:
        optimized = _trim_to_budget(optimized, budget)
    return optimized


def _trim_to_budget(itinerary: Itinerary, budget: float) -> Itinerary:
    days: list[ItineraryDay] = []
    running_cost = 0.0
    for day in itinerary.days:
        kept: list[Activity] = []
        for activity in sorted(day.activities, key=lambda item: item.cost):
            if running_cost + activity.cost <= budget or not kept:
                kept.append(activity)
                running_cost += activity.cost
        days.append(ItineraryDay(day=day.day, activities=kept, notes=list(day.notes)))
    return Itinerary(destination=itinerary.destination, days=days, currency=itinerary.currency)


def _replacement_activity(alternatives: list[Activity], used_names: set[str], *, indoor: bool) -> Activity | None:
    for activity in alternatives:
        key = activity.name.strip().lower()
        if key in used_names:
            continue
        if indoor and not activity.indoor:
            continue
        return activity
    for activity in alternatives:
        key = activity.name.strip().lower()
        if key not in used_names:
            return activity
    return None


def _rainy_days(weather: dict) -> set[int]:
    return {index for index, day in enumerate(weather.get("forecast", []), start=1) if day.get("is_rainy")}


def _activity_conflicts_with_avoid(activity: Activity, avoid: list[str]) -> bool:
    haystack = f"{activity.name} {activity.category} {activity.description}".lower()
    for item in avoid:
        normalized = item.strip().lower()
        if normalized and normalized in haystack:
            return True
        if normalized in {"food", "restaurants", "cafes"} and activity.category == "food":
            return True
        if normalized in {"museums", "museum"} and "museum" in haystack:
            return True
        if normalized in {"nightlife", "clubs"} and activity.category == "nightlife":
            return True
    return False

