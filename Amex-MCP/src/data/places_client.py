"""
Google Places API Integration
Surfaces real NYC restaurant data for dining and Resy credit use cases.
Falls back to curated mock restaurant data if no API key is configured.
"""

import os
import httpx
from typing import Optional

PLACES_API_BASE = "https://maps.googleapis.com/maps/api/place"

# ─── Known Resy Partner Restaurants (NYC) ────────────────────────────────────
KNOWN_RESY_PARTNERS_NYC = {
    "carbone", "via carota", "don angie", "the grill", "four horsemen",
    "lilia", "le bernardin", "eleven madison park", "daniel", "per se",
    "gramercy tavern", "the modern", "atomix", "jua", "aska", "dirt candy",
    "estela", "frenchette", "the river cafe", "lucali", "russ & daughters cafe",
    "balthazar", "the spotted pig", "red rooster", "nobu", "masa",
    "sushi nakazawa", "sushi yasuda", "peter luger", "keens steakhouse",
    "the palm", "delmonico's", "tavern on the green", "the rainbow room",
    "gabriel kreuther", "aquavit", "aureole", "jean-georges",
    "the mark restaurant", "the polo bar", "sant ambroeus", "cipriani",
    "harry's cafe & steak", "the odeon", "minetta tavern", "the waverly inn",
    "the beatrice inn", "the fat radish", "the dutch", "the breslin",
    "the john dory oyster bar", "the clocktower", "the nomad", "the ace hotel",
    # Queens
    "the dutch kills", "mu ramen", "john brown smokehouse", "casa enrique",
    "neo sushi", "the local", "tournesol",
}

# ─── Curated Mock Restaurants ─────────────────────────────────────────────────
MOCK_NYC_RESTAURANTS = {
    "west village": [
        {"place_id": "mock_wv_001", "name": "Via Carota", "vicinity": "51 Grove St, New York, NY 10014",
         "neighborhood": "West Village", "rating": 4.7, "user_ratings_total": 2847, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Italian",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/via-carota",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 85},
        {"place_id": "mock_wv_002", "name": "Don Angie", "vicinity": "103 Greenwich Ave, New York, NY 10014",
         "neighborhood": "West Village", "rating": 4.6, "user_ratings_total": 1923, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Italian-American",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/don-angie",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 90},
        {"place_id": "mock_wv_003", "name": "Buvette", "vicinity": "42 Grove St, New York, NY 10014",
         "neighborhood": "West Village", "rating": 4.5, "user_ratings_total": 3102, "price_level": 2,
         "types": ["restaurant", "bar"], "opening_hours": {"open_now": True}, "cuisine": "French",
         "resy_partner": False, "gold_credit_note": "4x MR points on dining spend", "avg_check_per_person": 55},
        {"place_id": "mock_wv_004", "name": "Carbone", "vicinity": "181 Thompson St, New York, NY 10012",
         "neighborhood": "Greenwich Village", "rating": 4.8, "user_ratings_total": 4521, "price_level": 4,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Italian-American",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/carbone",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 175},
        {"place_id": "mock_wv_005", "name": "The Spotted Pig", "vicinity": "314 W 11th St, New York, NY 10014",
         "neighborhood": "West Village", "rating": 4.3, "user_ratings_total": 2156, "price_level": 2,
         "types": ["restaurant", "bar"], "opening_hours": {"open_now": True}, "cuisine": "British-American",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/the-spotted-pig",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 65},
    ],
    "midtown": [
        {"place_id": "mock_mt_001", "name": "Le Bernardin", "vicinity": "155 W 51st St, New York, NY 10019",
         "neighborhood": "Midtown", "rating": 4.8, "user_ratings_total": 3847, "price_level": 4,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "French Seafood",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/le-bernardin",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 250},
        {"place_id": "mock_mt_002", "name": "The Modern", "vicinity": "9 W 53rd St, New York, NY 10019",
         "neighborhood": "Midtown", "rating": 4.6, "user_ratings_total": 1654, "price_level": 4,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Contemporary American",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/the-modern",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 180},
        {"place_id": "mock_mt_003", "name": "Gabriel Kreuther", "vicinity": "41 W 42nd St, New York, NY 10036",
         "neighborhood": "Midtown", "rating": 4.7, "user_ratings_total": 987, "price_level": 4,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Alsatian",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/gabriel-kreuther",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 200},
    ],
    "lower east side": [
        {"place_id": "mock_les_001", "name": "Estela", "vicinity": "47 E Houston St, New York, NY 10012",
         "neighborhood": "Lower East Side", "rating": 4.6, "user_ratings_total": 2341, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Mediterranean",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/estela",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 95},
        {"place_id": "mock_les_002", "name": "Dirt Candy", "vicinity": "86 Allen St, New York, NY 10002",
         "neighborhood": "Lower East Side", "rating": 4.5, "user_ratings_total": 1876, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Vegetarian",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/dirt-candy",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 80},
    ],
    "williamsburg": [
        {"place_id": "mock_wburg_001", "name": "Lilia", "vicinity": "567 Union Ave, Brooklyn, NY 11211",
         "neighborhood": "Williamsburg", "rating": 4.7, "user_ratings_total": 3214, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Italian",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/lilia",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 85},
        {"place_id": "mock_wburg_002", "name": "Four Horsemen", "vicinity": "295 Grand St, Brooklyn, NY 11211",
         "neighborhood": "Williamsburg", "rating": 4.5, "user_ratings_total": 1432, "price_level": 3,
         "types": ["restaurant", "bar"], "opening_hours": {"open_now": True}, "cuisine": "American",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/four-horsemen",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 75},
    ],
    "queens": [
        {"place_id": "mock_q_001", "name": "Casa Enrique", "vicinity": "5-48 49th Ave, Long Island City, NY 11101",
         "neighborhood": "Long Island City, Queens", "rating": 4.6, "user_ratings_total": 1876, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Mexican",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/casa-enrique",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 65},
        {"place_id": "mock_q_002", "name": "Mu Ramen", "vicinity": "12-09 Jackson Ave, Long Island City, NY 11101",
         "neighborhood": "Long Island City, Queens", "rating": 4.5, "user_ratings_total": 2341, "price_level": 2,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Japanese Ramen",
         "resy_partner": False, "gold_credit_note": "4x MR points on dining spend", "avg_check_per_person": 45},
        {"place_id": "mock_q_003", "name": "Tournesol", "vicinity": "50-12 Vernon Blvd, Long Island City, NY 11101",
         "neighborhood": "Long Island City, Queens", "rating": 4.4, "user_ratings_total": 987, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "French Bistro",
         "resy_partner": False, "gold_credit_note": "4x MR points on dining spend", "avg_check_per_person": 70},
        {"place_id": "mock_q_004", "name": "John Brown Smokehouse", "vicinity": "10-43 44th Dr, Long Island City, NY 11101",
         "neighborhood": "Long Island City, Queens", "rating": 4.3, "user_ratings_total": 1543, "price_level": 2,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "BBQ",
         "resy_partner": False, "gold_credit_note": "4x MR points on dining spend", "avg_check_per_person": 40},
        {"place_id": "mock_q_005", "name": "Neo Sushi", "vicinity": "87-09 Queens Blvd, Elmhurst, NY 11373",
         "neighborhood": "Elmhurst, Queens", "rating": 4.5, "user_ratings_total": 876, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Japanese",
         "resy_partner": False, "gold_credit_note": "4x MR points on dining spend", "avg_check_per_person": 80},
    ],
    "default": [
        {"place_id": "mock_nyc_001", "name": "Gramercy Tavern", "vicinity": "42 E 20th St, New York, NY 10003",
         "neighborhood": "Flatiron", "rating": 4.7, "user_ratings_total": 4123, "price_level": 4,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "American",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/gramercy-tavern",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 130},
        {"place_id": "mock_nyc_002", "name": "Atomix", "vicinity": "104 E 30th St, New York, NY 10016",
         "neighborhood": "NoMad", "rating": 4.9, "user_ratings_total": 876, "price_level": 4,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "Korean",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/atomix",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 350},
        {"place_id": "mock_nyc_003", "name": "Frenchette", "vicinity": "241 W Broadway, New York, NY 10013",
         "neighborhood": "Tribeca", "rating": 4.5, "user_ratings_total": 1987, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "French",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/frenchette",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 110},
        {"place_id": "mock_nyc_004", "name": "Balthazar", "vicinity": "80 Spring St, New York, NY 10012",
         "neighborhood": "SoHo", "rating": 4.4, "user_ratings_total": 5632, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "French Brasserie",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/balthazar",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 90},
        {"place_id": "mock_nyc_005", "name": "Minetta Tavern", "vicinity": "113 MacDougal St, New York, NY 10012",
         "neighborhood": "Greenwich Village", "rating": 4.5, "user_ratings_total": 2876, "price_level": 3,
         "types": ["restaurant"], "opening_hours": {"open_now": True}, "cuisine": "French-American",
         "resy_partner": True, "resy_url": "https://resy.com/cities/ny/minetta-tavern",
         "gold_credit_note": "Resy partner — $50 semi-annual credit may apply", "avg_check_per_person": 100},
    ],
}


def _detect_neighborhood(query: str) -> str:
    """Detect NYC neighborhood/borough from query string."""
    query_lower = query.lower()
    neighborhoods = {
        "west village": "west village",
        "greenwich village": "west village",
        "village": "west village",
        "midtown": "midtown",
        "times square": "midtown",
        "hell's kitchen": "midtown",
        "lower east side": "lower east side",
        "les": "lower east side",
        "williamsburg": "williamsburg",
        "brooklyn": "williamsburg",
        "astoria": "queens",
        "flushing": "queens",
        "long island city": "queens",
        "lic": "queens",
        "jackson heights": "queens",
        "forest hills": "queens",
        "elmhurst": "queens",
        "jamaica": "queens",
        "queens": "queens",
        "tribeca": "default",
        "soho": "default",
        "nomad": "default",
        "flatiron": "default",
        "upper east side": "midtown",
        "upper west side": "midtown",
        "harlem": "default",
        "bronx": "default",
        "staten island": "default",
    }
    for keyword, neighborhood in neighborhoods.items():
        if keyword in query_lower:
            return neighborhood
    return "default"


def _flag_resy_partner(restaurant: dict) -> dict:
    """Flag whether a restaurant is a known Resy partner."""
    name_lower = restaurant.get("name", "").lower()
    is_resy = any(partner in name_lower for partner in KNOWN_RESY_PARTNERS_NYC)
    restaurant["resy_partner"] = restaurant.get("resy_partner", is_resy)
    if restaurant["resy_partner"] and "gold_credit_note" not in restaurant:
        restaurant["gold_credit_note"] = "Resy partner — $50 semi-annual credit may apply"
    elif not restaurant["resy_partner"] and "gold_credit_note" not in restaurant:
        restaurant["gold_credit_note"] = "4x MR points on dining spend"
    return restaurant


async def get_nearby_dining(
    query: str,
    location: str = "New York City",
    max_results: int = 5,
) -> dict:
    """
    Search for restaurants using Google Places API.
    Falls back to curated mock data if no API key or API fails.
    """
    api_key = os.getenv("GOOGLE_PLACES_API_KEY", "")
    neighborhood = _detect_neighborhood(query)

    if not api_key:
        restaurants = MOCK_NYC_RESTAURANTS.get(neighborhood, MOCK_NYC_RESTAURANTS["default"])
        restaurants = [_flag_resy_partner(r.copy()) for r in restaurants[:max_results]]
        return {
            "restaurants": restaurants,
            "query": query,
            "neighborhood_detected": neighborhood,
            "total_found": len(restaurants),
            "data_source": "mock_curated",
            "resy_partners": [r["name"] for r in restaurants if r.get("resy_partner")],
            "gold_tip": "Book Resy partners through the Resy app with your Amex Gold card to apply your $50 semi-annual Resy credit.",
        }

    # Google Places Text Search — use the query directly, don't prepend "upscale"
    # so it works for any neighborhood including outer boroughs
    try:
        search_query = f"restaurants {query}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{PLACES_API_BASE}/textsearch/json",
                params={
                    "query": search_query,
                    "type": "restaurant",
                    "key": api_key,
                },
            )
            resp.raise_for_status()
            data = resp.json()

            status = data.get("status", "")
            results = data.get("results", [])

            # If Google returns nothing, fall back to mock
            if not results or status not in ("OK", "ZERO_RESULTS"):
                raise ValueError(f"Places API status: {status}")

            results = results[:max_results]
            restaurants = []
            for place in results:
                restaurant = {
                    "place_id": place.get("place_id"),
                    "name": place.get("name"),
                    "vicinity": place.get("formatted_address") or place.get("vicinity"),
                    "rating": place.get("rating"),
                    "user_ratings_total": place.get("user_ratings_total"),
                    "price_level": place.get("price_level"),
                    "types": place.get("types", []),
                    "opening_hours": place.get("opening_hours", {}),
                }
                restaurant = _flag_resy_partner(restaurant)
                restaurants.append(restaurant)

            if not restaurants:
                raise ValueError("No restaurant results from Places API")

            return {
                "restaurants": restaurants,
                "query": query,
                "neighborhood_detected": neighborhood,
                "total_found": len(restaurants),
                "data_source": "google_places",
                "resy_partners": [r["name"] for r in restaurants if r.get("resy_partner")],
                "gold_tip": "Book Resy partners through the Resy app with your Amex Gold card to apply your $50 semi-annual Resy credit.",
            }

    except Exception as e:
        # Fall back to mock data
        restaurants = MOCK_NYC_RESTAURANTS.get(neighborhood, MOCK_NYC_RESTAURANTS["default"])
        restaurants = [_flag_resy_partner(r.copy()) for r in restaurants[:max_results]]
        return {
            "restaurants": restaurants,
            "query": query,
            "neighborhood_detected": neighborhood,
            "total_found": len(restaurants),
            "data_source": "mock_fallback",
            "places_error": str(e),
            "resy_partners": [r["name"] for r in restaurants if r.get("resy_partner")],
            "gold_tip": "Book Resy partners through the Resy app with your Amex Gold card to apply your $50 semi-annual Resy credit.",
        }
