"""Geography helpers. Used for user default location now and delivery ETA in Task 3."""
import math

# Approximate city centres. A user without a precise address is placed here.
CITY_CENTRES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

_CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "madras": "Chennai",
}


def canonical_city(city: str | None) -> str:
    """Map user input ('bangalore', ' PUNE ') to one of our six cities; default Bengaluru."""
    if not city:
        return "Bengaluru"
    key = city.strip().lower()
    if key in _CITY_ALIASES:
        return _CITY_ALIASES[key]
    for name in CITY_CENTRES:
        if name.lower() == key:
            return name
    return city.strip().title()


def city_centre(city: str) -> tuple[float, float]:
    return CITY_CENTRES.get(canonical_city(city), CITY_CENTRES["Bengaluru"])


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))



# --- Delivery time model -----------------------------------------------------------------------
# ETA = prep time + travel time. Travel is a fixed hand-off plus a per-km rider speed (~30 km/h).
# Kept as constants so the README can state the model exactly and tests can pin it.
HANDOFF_MINUTES = 3
MINUTES_PER_KM = 2.0


def travel_minutes(distance_km: float) -> int:
    return round(HANDOFF_MINUTES + MINUTES_PER_KM * distance_km)