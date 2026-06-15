from __future__ import annotations

from app.models.activity import Activity


def normalize_category(categories: list[str] | str) -> str:
    text = _categories_text(categories)
    if any(
        term in text
        for term in [
            "catering.restaurant",
            "catering.cafe",
            "fast_food",
            "restaurant",
            "cafe",
            "bakery",
            "meal_takeaway",
            "food",
        ]
    ):
        return "food"
    if any(term in text for term in ["catering.bar", "nightclub", "night_club", "bar", "adult"]):
        return "nightlife"
    if any(term in text for term in ["leisure.park", "natural", "beach", "forest", "garden", "park"]):
        return "nature"
    if any(term in text for term in ["commercial", "shopping", "mall", "shop", "store", "book_store"]):
        return "shopping"
    if any(
        term in text
        for term in [
            "museum",
            "gallery",
            "art_gallery",
            "theatre",
            "tourist_attraction",
            "tourism",
            "historic",
            "heritage",
            "landmark",
            "performing_arts",
        ]
    ):
        return "culture"
    return "local spots"


def estimate_cost(category: str, categories: list[str] | str | None = None) -> float:
    category = category.lower()
    text = _categories_text(categories or [])
    if category == "nature":
        return 0.0
    if category == "food":
        return 24.0
    if category == "nightlife":
        return 35.0
    if category == "shopping":
        return 30.0
    if "museum" in text:
        return 16.0
    if category == "culture":
        return 14.0
    return 10.0


def estimate_duration(category: str) -> float:
    durations = {
        "food": 1.5,
        "nightlife": 2.5,
        "nature": 1.5,
        "shopping": 1.5,
        "culture": 2.0,
        "local spots": 1.5,
    }
    return durations.get(category.lower(), 1.5)


def rank_activities(activities: list[Activity], interests: list[str]) -> list[Activity]:
    scored = [(_score_activity(activity, interests), index, activity) for index, activity in enumerate(activities)]
    return [activity for score, _, activity in sorted(scored, key=lambda item: (-item[0], item[1]))]


def diversify_activities(activities: list[Activity], limit: int) -> list[Activity]:
    selected: list[Activity] = []
    category_counts: dict[str, int] = {}
    limit = max(1, limit)

    for activity in activities:
        count = category_counts.get(activity.category, 0)
        if count >= 3 and len(selected) < limit - 2:
            continue
        selected.append(activity)
        category_counts[activity.category] = count + 1
        if len(selected) >= limit:
            break

    if len(selected) < limit:
        seen = {activity.name.strip().lower() for activity in selected}
        for activity in activities:
            key = activity.name.strip().lower()
            if key in seen:
                continue
            selected.append(activity)
            seen.add(key)
            if len(selected) >= limit:
                break

    return selected


def _score_activity(activity: Activity, interests: list[str]) -> int:
    score = 0
    haystack = f"{activity.name} {activity.category} {activity.description}".lower()
    for interest in interests:
        normalized = interest.strip().lower()
        if not normalized:
            continue
        if normalized == activity.category.lower():
            score += 6
        elif normalized in activity.name.lower():
            score += 4
        elif normalized in haystack:
            score += 2
        elif normalized == "history" and activity.category == "culture":
            score += 2
        elif normalized == "local spots" and activity.category in {"local spots", "food", "culture"}:
            score += 1
    if activity.source in {"google_places", "google_places_new"}:
        score += 1
    return score


def _categories_text(categories: list[str] | str) -> str:
    if isinstance(categories, str):
        return categories.lower()
    return " ".join(str(category).lower() for category in categories)
