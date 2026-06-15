from __future__ import annotations

import os
import re
import unicodedata

import requests

from app.models.activity import Activity
from app.services.activity_ranker import (
    diversify_activities,
    estimate_cost,
    estimate_duration,
    normalize_category,
    rank_activities,
)


FALLBACK_ACTIVITIES = [
    Activity("Local food market", "food", "Authentic street food and local snacks.", 18, 2, False),
    Activity("Historic old town walk", "culture", "Self-guided walk through local architecture.", 0, 2, False),
    Activity("Interactive game cafe", "gaming", "Board games, arcade machines, and casual food.", 25, 2, True),
    Activity("Anime and comic shop area", "anime", "Specialty shops and pop culture stores.", 15, 1.5, True),
    Activity("City museum", "culture", "Indoor museum option for bad weather.", 16, 2, True),
    Activity("Local history museum", "culture", "Indoor exhibition focused on city history.", 14, 2, True),
    Activity("Public art gallery", "culture", "Indoor gallery with accessible culture and art.", 12, 1.5, True),
    Activity("Historic exhibition hall", "culture", "Indoor cultural stop with historical context.", 10, 1.5, True),
    Activity("Night market district", "nightlife", "Evening food stalls and casual nightlife.", 30, 2.5, False),
    Activity("Urban park viewpoint", "nature", "Relaxed outdoor break with city views.", 0, 1.5, False),
]

GOOGLE_PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
GOOGLE_PLACES_FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.googleMapsUri",
        "places.location",
        "places.priceLevel",
        "places.primaryType",
        "places.rating",
        "places.types",
        "places.websiteUri",
    ]
)


def search_places(destination: str, interests: list[str], limit: int = 12) -> list[Activity]:
    """
    Search real places via Google Places API New Text Search.
    Falls back to curated local activities without a Google Places key.
    """
    google_api_key = _google_places_api_key()
    if not google_api_key:
        return _filter_fallback(interests, limit)

    try:
        google_activities = _search_google_activities(destination, interests, limit, google_api_key)
    except requests.RequestException:
        return _filter_fallback(interests, limit)

    return google_activities or _filter_fallback(interests, limit)


def search_indoor_places(destination: str, limit: int = 8) -> list[Activity]:
    google_api_key = _google_places_api_key()
    fallback = [activity for activity in FALLBACK_ACTIVITIES if activity.indoor][:limit]
    if not google_api_key:
        return fallback

    try:
        google_activities = _search_google_indoor_activities(destination, limit, google_api_key)
    except requests.RequestException:
        return fallback
    return google_activities or fallback


def _filter_fallback(interests: list[str], limit: int) -> list[Activity]:
    matches = [activity for activity in FALLBACK_ACTIVITIES if activity.matches_any_interest(interests)]
    return (matches or FALLBACK_ACTIVITIES)[:limit]


def _google_places_api_key() -> str | None:
    return os.getenv("GOOGLE_PLACES_API_KEY") or os.getenv("GOOGLE_MAPS_API_KEY")


def _search_google_activities(
    destination: str,
    interests: list[str],
    limit: int,
    api_key: str,
) -> list[Activity]:
    places = _balanced_google_places(
        destination=destination,
        interests=interests,
        limit=limit,
        api_key=api_key,
    )
    activities = [_activity_from_google_place(place) for place in places]
    activities = [activity for activity in activities if activity.name]
    activities = _deduplicate_activities(activities)
    ranked = rank_activities(activities, interests)
    return diversify_activities(ranked, limit)


def _search_google_indoor_activities(destination: str, limit: int, api_key: str) -> list[Activity]:
    places: list[dict] = []
    per_query_limit = max(4, min(10, limit))
    for query in ["museums galleries indoor attractions", "cafes book stores shopping malls"]:
        places.extend(
            _google_places_text_search(
                destination=destination,
                query=query,
                limit=per_query_limit,
                api_key=api_key,
            )
        )
    activities = [_activity_from_google_place(place) for place in places]
    activities = [activity for activity in activities if activity.name]
    activities.extend(activity for activity in FALLBACK_ACTIVITIES if activity.indoor)
    activities = _deduplicate_activities(activities)
    indoor_activities = [activity for activity in activities if activity.indoor]
    ranked = rank_activities(indoor_activities or activities, ["culture", "shopping", "food"])
    return ranked[:limit]


def _balanced_google_places(
    *,
    destination: str,
    interests: list[str],
    limit: int,
    api_key: str,
) -> list[dict]:
    grouped_queries = _google_queries_for_interests(interests)
    per_group_limit = max(4, min(10, limit))
    places: list[dict] = []
    for query in grouped_queries.values():
        places.extend(
            _google_places_text_search(
                destination=destination,
                query=query,
                limit=per_group_limit,
                api_key=api_key,
            )
        )
    return places


def _google_queries_for_interests(interests: list[str]) -> dict[str, str]:
    query_by_interest = {
        "anime": "anime manga comic pop culture shops",
        "culture": "cultural attractions museums galleries",
        "food": "restaurants cafes street food markets",
        "gaming": "arcades board game cafes gaming venues",
        "hidden gems": "hidden gems local attractions",
        "history": "historic landmarks museums old town",
        "local": "local favorites hidden gems",
        "local spots": "local favorites hidden gems",
        "luxury": "luxury experiences fine dining",
        "nature": "parks gardens viewpoints nature",
        "nightlife": "bars nightlife live music",
        "shopping": "shopping streets boutiques markets",
        "sport": "sports activities stadiums",
    }
    queries: dict[str, str] = {}
    normalized_interests = [interest.strip().lower() for interest in interests if interest.strip()]
    for interest in normalized_interests:
        query = query_by_interest.get(interest, f"{interest} places")
        label = re.sub(r"[^a-z0-9]+", "_", interest).strip("_") or "custom"
        queries.setdefault(label, query)

    if not queries:
        queries["culture"] = query_by_interest["culture"]
        queries["food"] = query_by_interest["food"]
    elif len(queries) == 1:
        queries.setdefault("local_spots", query_by_interest["local spots"])
    return queries


def _google_places_text_search(
    *,
    destination: str,
    query: str,
    limit: int,
    api_key: str,
) -> list[dict]:
    body = {
        "textQuery": f"{query} in {destination}",
        "pageSize": max(1, min(limit, 20)),
    }
    language_code = os.getenv("GOOGLE_PLACES_LANGUAGE", "de").strip()
    if language_code:
        body["languageCode"] = language_code

    response = requests.post(
        GOOGLE_PLACES_TEXT_SEARCH_URL,
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": GOOGLE_PLACES_FIELD_MASK,
        },
        json=body,
        timeout=20,
    )
    response.raise_for_status()
    data = response.json()
    return data.get("places", []) or []


def _activity_from_google_place(place: dict) -> Activity:
    display_name = place.get("displayName") or {}
    name = display_name.get("text", "") if isinstance(display_name, dict) else str(display_name)
    types = place.get("types") or []
    primary_type = place.get("primaryType")
    categories = [category for category in [primary_type, *types] if category]
    category = normalize_category(categories)
    location = place.get("location") or {}

    description_parts = []
    if place.get("formattedAddress"):
        description_parts.append(place["formattedAddress"])
    if place.get("rating"):
        description_parts.append(f"Rating: {place['rating']}")
    if place.get("googleMapsUri"):
        description_parts.append(f"Maps: {place['googleMapsUri']}")
    if place.get("websiteUri"):
        description_parts.append(f"Website: {place['websiteUri']}")

    indoor = any(
        key in str(categories).lower()
        for key in [
            "art_gallery",
            "bakery",
            "book_store",
            "cafe",
            "cinema",
            "museum",
            "movie_theater",
            "restaurant",
            "shopping_mall",
            "store",
        ]
    )
    return Activity(
        name=name,
        category=category,
        description=" | ".join(description_parts),
        cost=_estimate_google_cost(category, categories, place.get("priceLevel")),
        duration_hours=estimate_duration(category),
        indoor=indoor,
        latitude=_float_or_none(location.get("latitude")),
        longitude=_float_or_none(location.get("longitude")),
        source="google_places_new",
    )


def _estimate_google_cost(category: str, categories: list[str], price_level: str | None) -> float:
    base_cost = estimate_cost(category, categories)
    normalized_price = str(price_level or "").upper()
    if normalized_price == "PRICE_LEVEL_FREE":
        return 0.0
    if normalized_price == "PRICE_LEVEL_INEXPENSIVE":
        return min(base_cost, 15.0)
    if normalized_price == "PRICE_LEVEL_MODERATE":
        return max(base_cost, 24.0)
    if normalized_price == "PRICE_LEVEL_EXPENSIVE":
        return max(base_cost, 45.0)
    if normalized_price == "PRICE_LEVEL_VERY_EXPENSIVE":
        return max(base_cost, 80.0)
    return base_cost


def _float_or_none(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _deduplicate_activities(activities: list[Activity]) -> list[Activity]:
    unique: list[Activity] = []
    seen_names: set[str] = set()
    seen_nearby: set[tuple[str, float | None, float | None]] = set()
    for activity in activities:
        normalized_name = _normalize_name(activity.name)
        nearby_key = (
            normalized_name,
            round(activity.latitude, 4) if activity.latitude is not None else None,
            round(activity.longitude, 4) if activity.longitude is not None else None,
        )
        if normalized_name in seen_names or nearby_key in seen_nearby:
            continue
        seen_names.add(normalized_name)
        seen_nearby.add(nearby_key)
        unique.append(activity)
    return unique


def _normalize_name(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", ascii_name.lower()).strip()
