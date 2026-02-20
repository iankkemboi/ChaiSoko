import httpx
import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

BERLIN_BBOX = {
    "south": 52.3382,
    "west": 13.0883,
    "north": 52.6755,
    "east": 13.7611,
}

CATEGORY_TO_OSM_TAGS = {
    "tea_shop": [
        '["shop"="tea"]',
        '["name"~"[Tt]ee|[Tt]ea"]["shop"]',
    ],
    "concept_store": [
        '["shop"="general"]["name"~"[Cc]oncept|[Ll]ifestyle"]',
    ],
    "bio_supermarket": [
        '["shop"="supermarket"]["name"~"[Bb]io|[Oo]rganic|Alnatura|denn"]',
        '["shop"="organic"]',
    ],
    "health_food_store": [
        '["shop"="health_food"]',
        '["shop"="herbalist"]',
    ],
    "organic_wholesaler": [
        '["shop"="wholesale"]["name"~"[Bb]io|[Oo]rganic"]',
    ],
    "supermarket": [
        '["shop"="supermarket"]',
    ],
    "hotel": [
        '["tourism"="hotel"]',
    ],
    "restaurant": [
        '["amenity"="restaurant"]',
    ],
    "gift_shop": [
        '["shop"="gift"]',
    ],
}

BERLIN_DISTRICTS = [
    "Mitte", "Friedrichshain-Kreuzberg", "Pankow", "Charlottenburg-Wilmersdorf",
    "Spandau", "Steglitz-Zehlendorf", "Tempelhof-Schöneberg", "Neukölln",
    "Treptow-Köpenick", "Marzahn-Hellersdorf", "Lichtenberg", "Reinickendorf",
]

OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def build_overpass_query(categories: List[str], district: Optional[str] = None) -> str:
    bbox = f"{BERLIN_BBOX['south']},{BERLIN_BBOX['west']},{BERLIN_BBOX['north']},{BERLIN_BBOX['east']}"
    queries = []

    for category in categories:
        tags = CATEGORY_TO_OSM_TAGS.get(category, [])
        if not tags:
            logger.warning(f"No OSM tags mapped for category: {category}")
        for tag in tags:
            queries.append(f'  node{tag}({bbox});')
            queries.append(f'  way{tag}({bbox});')

    query = f"""[out:json][timeout:60];
(
{chr(10).join(queries)}
);
out center body;"""
    logger.debug(f"Built Overpass query with {len(queries)} tag clauses for categories: {categories}")
    return query


async def scrape_osm(categories: List[str], district: Optional[str] = None) -> List[Dict]:
    query = build_overpass_query(categories, district)
    logger.info(f"[OSM] Starting scrape for categories={categories}, district={district}")
    logger.info(f"[OSM] Overpass URL: {OVERPASS_URL}")

    try:
        async with httpx.AsyncClient(timeout=90) as client:
            logger.info("[OSM] Sending POST request to Overpass API...")
            response = await client.post(OVERPASS_URL, data={"data": query})
            logger.info(f"[OSM] Overpass response status: {response.status_code}")
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException:
        logger.error("[OSM] Overpass API request timed out after 90s")
        raise
    except httpx.HTTPStatusError as e:
        logger.error(f"[OSM] Overpass API returned HTTP {e.response.status_code}: {e.response.text[:500]}")
        raise
    except Exception as e:
        logger.error(f"[OSM] Overpass API request failed: {type(e).__name__}: {e}")
        raise

    elements = data.get("elements", [])
    logger.info(f"[OSM] Received {len(elements)} raw elements from Overpass")
    results = []

    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name")
        if not name:
            continue

        lat = el.get("lat") or (el.get("center", {}).get("lat"))
        lon = el.get("lon") or (el.get("center", {}).get("lon"))

        address_parts = []
        street = tags.get("addr:street", "")
        housenumber = tags.get("addr:housenumber", "")
        if street:
            address_parts.append(f"{street} {housenumber}".strip())

        city = tags.get("addr:city", "Berlin")
        postal_code = tags.get("addr:postcode", "")

        address = ", ".join(address_parts) if address_parts else f"Berlin {postal_code}"

        detected_district = tags.get("addr:suburb", tags.get("addr:district", "Berlin"))
        if district:
            detected_district = district

        business_type = detect_business_type(tags, categories)

        results.append({
            "name": name,
            "address": address,
            "district": detected_district,
            "postal_code": postal_code or "10000",
            "latitude": lat,
            "longitude": lon,
            "phone": tags.get("phone") or tags.get("contact:phone"),
            "email": tags.get("email") or tags.get("contact:email"),
            "website": tags.get("website") or tags.get("contact:website"),
            "source_url": f"https://www.openstreetmap.org/node/{el.get('id', '')}",
            "business_type": business_type,
        })

    skipped_no_name = len(elements) - len(results)
    logger.info(f"[OSM] Scrape complete: {len(results)} businesses extracted, {skipped_no_name} skipped (no name)")
    for r in results[:5]:
        logger.debug(f"[OSM]   Sample: {r['name']} | {r['business_type']} | {r.get('district')}")
    return results


def detect_business_type(tags: Dict, target_categories: List[str]) -> str:
    shop = tags.get("shop", "")
    amenity = tags.get("amenity", "")
    tourism = tags.get("tourism", "")
    name_lower = tags.get("name", "").lower()

    if shop == "tea" or "tee" in name_lower or "tea" in name_lower:
        return "tea_shop"
    if shop == "organic" or "bio" in name_lower:
        return "bio_supermarket"
    if shop == "health_food" or shop == "herbalist":
        return "health_food_store"
    if shop == "supermarket":
        if "bio" in name_lower or "organic" in name_lower or "alnatura" in name_lower:
            return "bio_supermarket"
        return "supermarket"
    if shop == "gift":
        return "gift_shop"
    if tourism == "hotel":
        return "hotel"
    if amenity == "restaurant":
        return "restaurant"
    if shop in ("general", "department"):
        return "concept_store"
    if shop == "wholesale":
        return "organic_wholesaler"

    return target_categories[0] if target_categories else "other"
