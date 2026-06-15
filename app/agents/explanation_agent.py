from __future__ import annotations

from app.models.activity import Activity
from app.models.itinerary import Itinerary, ValidationResult
from app.models.user_profile import UserProfile
from app.tools.openai_runtime import demo_fallback_enabled, generate_json


def explain_travel_plan(
    *,
    itinerary: Itinerary,
    profile: UserProfile,
    weather: dict,
    activities: list[Activity],
    validation: ValidationResult,
    optimized: bool,
) -> dict:
    if demo_fallback_enabled():
        return _demo_explanation(itinerary, profile, weather, validation, optimized)

    data = generate_json(
        system_prompt=(
            "You explain why a travel plan fits a user profile. "
            "Return strict JSON with keys: summary, preference_reasoning, data_sources, "
            "validation_result, optimization_result, caveats. Keep every value concise."
        ),
        payload={
            "itinerary": {
                "destination": itinerary.destination,
                "total_cost": itinerary.total_cost,
                "days": [
                    {
                        "day": day.day,
                        "activities": [activity.name for activity in day.activities],
                        "notes": day.notes,
                    }
                    for day in itinerary.days
                ],
            },
            "profile": profile.to_dict(),
            "weather": weather,
            "activity_count": len(activities),
            "validation": {
                "ok": validation.ok,
                "issues": [
                    {
                        "severity": issue.severity,
                        "type": issue.issue_type,
                        "message": issue.message,
                    }
                    for issue in validation.issues
                ],
            },
            "optimized": optimized,
        },
        model_env="OPENAI_EXPLANATION_MODEL",
    )
    return _normalize_explanation(data)


def _demo_explanation(
    itinerary: Itinerary,
    profile: UserProfile,
    weather: dict,
    validation: ValidationResult,
    optimized: bool,
) -> dict:
    interests = ", ".join(profile.interests[:6]) or "den angegebenen Interessen"
    return {
        "summary": f"Der Plan fuer {itinerary.destination} priorisiert {interests}.",
        "preference_reasoning": [
            f"Interessen beruecksichtigt: {interests}.",
            f"Reisestil: {profile.travel_style}.",
            f"Budgetpraeferenz: {profile.budget_preference}.",
        ],
        "data_sources": [
            "Nutzerformular",
            "gespeicherte User Memory",
            *profile.uploaded_sources,
            weather.get("provider", "weather"),
        ],
        "validation_result": "Keine offenen Validierungsprobleme." if validation.ok else f"{len(validation.issues)} Problem(e) gefunden.",
        "optimization_result": "Plan wurde optimiert." if optimized else "Keine Optimierung noetig.",
        "caveats": [
            "Externe Verfuegbarkeit, Oeffnungszeiten und Ticketpreise sollten vor Buchung geprueft werden."
        ],
    }


def _normalize_explanation(data: dict) -> dict:
    return {
        "summary": str(data.get("summary", "")),
        "preference_reasoning": _as_string_list(data.get("preference_reasoning")),
        "data_sources": _as_string_list(data.get("data_sources")),
        "validation_result": str(data.get("validation_result", "")),
        "optimization_result": str(data.get("optimization_result", "")),
        "caveats": _as_string_list(data.get("caveats")),
    }


def _as_string_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if value is None:
        return []
    return [str(value)] if str(value).strip() else []
