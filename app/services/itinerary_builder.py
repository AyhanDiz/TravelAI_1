from __future__ import annotations

from app.models.activity import Activity
from app.models.itinerary import Itinerary, ItineraryDay
from app.models.user_profile import UserProfile


def build_rule_based_itinerary(
    destination: str,
    days: int,
    budget: float,
    activities: list[Activity],
    weather: dict,
    profile: UserProfile,
) -> Itinerary:
    days = max(1, min(int(days), 14))
    activities_per_day = 2 if profile.travel_style == "relaxed" else 3
    selected = _select_budget_aware_activities(activities, budget, days * activities_per_day)
    plan_days: list[ItineraryDay] = []

    for day_number in range(1, days + 1):
        start = (day_number - 1) * activities_per_day
        day_activities = selected[start : start + activities_per_day]
        if not day_activities:
            day_activities = selected[:activities_per_day]
        notes = _weather_notes(weather, day_number, day_activities)
        plan_days.append(ItineraryDay(day=day_number, activities=day_activities, notes=notes))

    return Itinerary(destination=destination, days=plan_days)


def _select_budget_aware_activities(activities: list[Activity], budget: float, limit: int) -> list[Activity]:
    if not activities:
        return []

    selected: list[Activity] = []
    total_cost = 0.0
    for activity in activities:
        if len(selected) >= limit:
            break
        if total_cost + activity.cost <= budget or len(selected) < max(1, min(3, limit)):
            selected.append(activity)
            total_cost += activity.cost

    return selected or activities[:limit]


def _weather_notes(weather: dict, day_number: int, activities: list[Activity]) -> list[str]:
    forecast = weather.get("forecast", [])
    day_weather = forecast[day_number - 1] if day_number - 1 < len(forecast) else {}
    if not day_weather.get("is_rainy"):
        return []
    if any(not activity.indoor for activity in activities):
        return ["Regenrisiko: Indoor-Alternativen pruefen."]
    return ["Regenrisiko: Indoor-Aktivitaeten priorisiert."]

