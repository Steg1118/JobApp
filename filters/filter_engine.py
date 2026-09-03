"""Applies filters/settings.yaml rules to a list of normalized postings."""
from __future__ import annotations

import re
from math import atan2, cos, radians, sin, sqrt
from pathlib import Path

import yaml

SETTINGS_PATH = Path(__file__).parent / "settings.yaml"

_MASTERS_RE = re.compile(r"\bmaster'?s?\b", re.IGNORECASE)
_PHD_RE = re.compile(r"\bph\.?d\.?\b", re.IGNORECASE)
_MASTERS_REQUIRED_RE = re.compile(r"\bmaster'?s?\s+(required|degree required)\b", re.IGNORECASE)
_PHD_REQUIRED_RE = re.compile(r"\bph\.?d\.?\s+(required|degree required)\b", re.IGNORECASE)

_SEASON_YEAR_RE = re.compile(r"\b(winter|spring|summer|fall|autumn)\s*'?(20\d{2})\b", re.IGNORECASE)
_SEASON_START_MONTH = {"winter": 1, "spring": 3, "summer": 6, "fall": 9, "autumn": 9}

# Known city -> (lat, lon), most-specific names first so e.g. "south san
# francisco" matches before the "san francisco" substring it contains. Just
# enough coverage for the companies in sources/company_list.yaml plus the
# Sacramento-area cities near home -- unmatched locations fall back to
# "Unspecified" rather than guessing.
CITY_COORDS: dict[str, tuple[float, float]] = {
    "placerville": (38.7296, -120.7985),
    "sacramento": (38.5816, -121.4944),
    "rancho cordova": (38.5891, -121.3020),
    "folsom": (38.6779, -121.1761),
    "el dorado hills": (38.6857, -121.0838),
    "roseville": (38.7521, -121.2880),
    "elk grove": (38.4088, -121.3716),
    "davis, ca": (38.5449, -121.7405),
    "south san francisco": (37.6547, -122.4077),
    "san francisco": (37.7749, -122.4194),
    "san mateo": (37.5629, -122.3255),
    "santa clara": (37.3541, -121.9552),
    "san jose": (37.3382, -121.8863),
    "mountain view": (37.3861, -122.0839),
    "sunnyvale": (37.3688, -122.0363),
    "palo alto": (37.4419, -122.1430),
    "redwood city": (37.4852, -122.2364),
    "menlo park": (37.4530, -122.1817),
    "oakland": (37.8044, -122.2712),
    "berkeley": (37.8715, -122.2730),
    "emeryville": (37.8313, -122.2852),
    "los angeles": (34.0522, -118.2437),
    "santa monica": (34.0195, -118.4912),
    "culver city": (34.0211, -118.3965),
    "burbank": (34.1808, -118.3090),
    "irvine": (33.6846, -117.8265),
    "san diego": (32.7157, -117.1611),
    "seattle": (47.6062, -122.3321),
    "bellevue": (47.6101, -122.2015),
    "redmond": (47.6740, -122.1215),
    "kirkland": (47.6769, -122.2060),
    "portland": (45.5152, -122.6784),
    "hillsboro": (45.5228, -122.9826),
    "denver": (39.7392, -104.9903),
    "salt lake city": (40.7608, -111.8910),
    "bozeman": (45.6770, -111.0429),
    "phoenix": (33.4484, -112.0740),
    "austin": (30.2672, -97.7431),
    "dallas": (32.7767, -96.7970),
    "new york": (40.7128, -74.0060),
    "boston": (42.3601, -71.0589),
    "washington, dc": (38.9072, -77.0369),
    "bethesda": (38.9847, -77.0947),
    "cary, nc": (35.7915, -78.7811),
    "raleigh": (35.7796, -78.6382),
    "pittsburgh": (40.4406, -79.9959),
    "atlanta": (33.7490, -84.3880),
    "miami": (25.7617, -80.1918),
    "chicago": (41.8781, -87.6298),
    "minneapolis": (44.9778, -93.2650),
    "london": (51.5074, -0.1278),
    "cambridge": (52.2053, 0.1218),
    "amsterdam": (52.3676, 4.9041),
    "helsinki": (60.1699, 24.9384),
    "toronto": (43.6532, -79.3832),
    "vancouver": (49.2827, -123.1207),
    "montreal": (45.5019, -73.5674),
}

# (max miles, tier label), checked in order -- first threshold a posting's
# distance falls under wins. Anything past the last threshold is "Far".
DISTANCE_TIERS = [
    (60, "Near home"),
    (150, "Bay Area / NorCal"),
    (500, "California / West Coast"),
    (1000, "Regional US"),
]
DISTANCE_TIER_FAR = "Far"
DISTANCE_TIER_REMOTE = "Remote"
DISTANCE_TIER_UNSPECIFIED = "Unspecified"
# Display order for the checklist's distance filter, nearest first.
DISTANCE_TIER_ORDER = [label for _, label in DISTANCE_TIERS] + [
    DISTANCE_TIER_FAR,
    DISTANCE_TIER_REMOTE,
    DISTANCE_TIER_UNSPECIFIED,
]


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius_miles = 3958.8
    lat1, lon1, lat2, lon2 = (radians(x) for x in (lat1, lon1, lat2, lon2))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return earth_radius_miles * 2 * atan2(sqrt(a), sqrt(1 - a))


def extract_distance_info(posting: dict, settings: dict) -> tuple[float | None, str]:
    """Best-effort straight-line miles from home and the distance tier that
    puts a posting in, for the checklist's distance filter. Matches known
    city names in the free-text location field (see CITY_COORDS); postings
    with an unrecognized or missing location fall back to "Unspecified" --
    not a hard gate, just informational.
    """
    loc = (posting.get("location") or "").lower()
    if not loc:
        return None, DISTANCE_TIER_UNSPECIFIED
    if "remote" in loc:
        return None, DISTANCE_TIER_REMOTE

    home = settings.get("home", {})
    home_lat, home_lon = home.get("lat"), home.get("lon")
    if home_lat is None or home_lon is None:
        return None, DISTANCE_TIER_UNSPECIFIED

    for city, (lat, lon) in CITY_COORDS.items():
        if city in loc:
            miles = _haversine_miles(home_lat, home_lon, lat, lon)
            for threshold, label in DISTANCE_TIERS:
                if miles <= threshold:
                    return miles, label
            return miles, DISTANCE_TIER_FAR

    return None, DISTANCE_TIER_UNSPECIFIED


def _keyword_in(title: str, keyword: str) -> bool:
    """Whole-word/phrase match, so short keywords like "unity" or "ea" don't
    match as a substring of an unrelated word (e.g. "unity" inside "Community").
    """
    keyword = keyword.strip()
    if not keyword:
        return False
    pattern = r"(?<![A-Za-z0-9])" + re.escape(keyword) + r"(?![A-Za-z0-9])"
    return re.search(pattern, title, re.IGNORECASE) is not None


def matches_role(posting: dict, settings: dict) -> bool:
    title = posting.get("title") or ""
    excludes = settings["role_focus"].get("exclude_keywords", [])
    if any(_keyword_in(title, e) for e in excludes):
        return False
    seniority_excludes = settings["role_focus"].get("exclude_seniority_keywords", [])
    if any(_keyword_in(title, e) for e in seniority_excludes):
        return False
    includes = settings["role_focus"].get("include_keywords", [])
    return any(_keyword_in(title, i) for i in includes)


def matches_degree_requirements(posting: dict, settings: dict) -> bool:
    """Best-effort: only excludes postings whose *title* flags an advanced-degree
    requirement. Full-text description scanning happens later in the tailor step,
    where the JD is fetched in full anyway — doing it here would mean re-fetching
    every posting's description just to filter, which is wasteful at this stage.
    """
    title = posting.get("title") or ""
    rules = settings["degree_requirements"]
    if rules.get("exclude_masters_only") and _MASTERS_REQUIRED_RE.search(title):
        return False
    if rules.get("exclude_phd_only") and _PHD_REQUIRED_RE.search(title):
        return False
    return True


def extract_start_signal(title: str) -> str | None:
    """Best-effort "Season YYYY" extracted from a title, e.g. "[Summer 2027] ..."
    -> "Summer 2027". Returns None if no season+year is mentioned (common for
    full-time/new-grad roles, which usually don't pin a specific start month)."""
    match = _SEASON_YEAR_RE.search(title or "")
    if not match:
        return None
    return f"{match.group(1).title()} {match.group(2)}"


def matches_start_availability(posting: dict, settings: dict) -> bool:
    """Excludes postings whose title mentions a season+year start earlier than
    `availability.earliest_start` (e.g. still in school -- can't start an
    internship this summer). Postings with no season/year in the title (most
    full-time/new-grad roles) are never excluded by this rule -- there's no
    signal to act on, and those start dates are usually negotiable anyway.
    """
    earliest = settings.get("availability", {}).get("earliest_start")
    if not earliest:
        return True

    match = _SEASON_YEAR_RE.search(posting.get("title") or "")
    if not match:
        return True

    season, year = match.group(1).lower(), int(match.group(2))
    posting_start = (year, _SEASON_START_MONTH[season])
    earliest_year, earliest_month = (int(x) for x in earliest.split("-"))
    return posting_start >= (earliest_year, earliest_month)


def compute_tier(posting: dict, settings: dict) -> int:
    """1 = dream/high-fit company (worth hand-tailoring), 3 = long-shot/volume
    play, 2 = everything else (default). Purely a visual priority tag for you
    to decide how much effort an application deserves -- it doesn't filter,
    sort, or change anything automatically.
    """
    tiers = settings.get("companies", {}).get("tiers", {})
    slug = (posting.get("company_slug") or "").lower()
    name = (posting.get("company") or "").lower()

    tier_1 = {s.lower() for s in tiers.get("tier_1", [])}
    tier_3 = {s.lower() for s in tiers.get("tier_3", [])}
    if slug in tier_1 or name in tier_1:
        return 1
    if slug in tier_3 or name in tier_3:
        return 3
    return 2


def apply_filters(postings: list[dict], settings: dict | None = None) -> list[dict]:
    """Return only postings that pass role, degree, and start-availability filters.
    Location is not a filter -- see extract_distance_info for the UI filter instead.
    """
    settings = settings or load_settings()
    return [
        p
        for p in postings
        if matches_role(p, settings)
        and matches_degree_requirements(p, settings)
        and matches_start_availability(p, settings)
    ]
