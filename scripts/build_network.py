#!/usr/bin/env python3
"""Build the small browser-ready rail dataset used by the map.

Route geometry and station locations come from TfL's Unified API. The policy
allow-list is deliberately maintained here: the map only contains services on
which a full-size bicycle can be taken off-peak without an advance reservation.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import urllib.request
from pathlib import Path
from typing import Any, Iterable


API = "https://api.tfl.gov.uk/Line/{line}/Route/Sequence/outbound?serviceTypes=Regular"
BOUNDS = (-0.57, 51.28, 0.36, 51.70)  # Greater London plus useful edge stations
NATIONAL_RAIL_COLOUR = "#087f5b"

TFL_LINES = {
    "bakerloo": ("Bakerloo", "#B36305"),
    "central": ("Central", "#E32017"),
    "circle": ("Circle", "#E3B600"),
    "district": ("District", "#00782A"),
    "dlr": ("DLR", "#00A4A7"),
    "elizabeth": ("Elizabeth line", "#6950A1"),
    "hammersmith-city": ("Hammersmith & City", "#D783A7"),
    "jubilee": ("Jubilee", "#737A7D"),
    "liberty": ("Liberty", "#5F666D"),
    "lioness": ("Lioness", "#D97600"),
    "metropolitan": ("Metropolitan", "#9B0056"),
    "mildmay": ("Mildmay", "#0077AD"),
    "northern": ("Northern", "#202124"),
    "piccadilly": ("Piccadilly", "#003688"),
    "suffragette": ("Suffragette", "#6E2B62"),
    "weaver": ("Weaver", "#9B0058"),
    "windrush": ("Windrush", "#D62929"),
}

NATIONAL_RAIL_LINES = {
    "c2c": {
        "name": "c2c",
        "source": "https://www.c2c-online.co.uk/stations-and-services/onboard-experience/advice-for-cyclists/",
        "summary": "No reservation. Bikes use the designated area, subject to space.",
    },
    "chiltern-railways": {
        "name": "Chiltern Railways",
        "source": "https://www.chilternrailways.co.uk/customer-service/travelling-your-bike",
        "summary": "No reservation. Carried subject to space and staff discretion.",
    },
    "greater-anglia": {
        "name": "Greater Anglia",
        "source": "https://www.greateranglia.co.uk/travel-information/your-journey/cycling",
        "summary": "No reservation on the commuter services shown; spaces are first-come, first-served.",
    },
    "great-northern": {
        "name": "Great Northern",
        "source": "https://www.greatnorthernrail.com/travel-information/onboard-travel/bringing-a-bike",
        "summary": "No reservation. Carried free, subject to space. Not permitted between Drayton Park and Moorgate.",
    },
    "heathrow-express": {
        "name": "Heathrow Express",
        "source": "https://www.heathrowexpress.com/en-us/bike-scooter-information",
        "summary": "No reservation and no charge, subject to space.",
    },
    "southeastern": {
        "name": "Southeastern",
        "source": "https://www.southeasternrailway.co.uk/travel-information/on-board/cycles",
        "summary": "No reservation. At least two bikes per train, first-come, first-served.",
    },
    "southern": {
        "name": "Southern",
        "source": "https://www.southernrailway.com/travel-information/onboard-travel/bringing-a-bike",
        "summary": "No reservation. Carried free, subject to space.",
    },
    "south-western-railway": {
        "name": "South Western Railway",
        "source": "https://www.southwesternrailway.com/travelling-with-us/travelling-with-a-bike",
        "summary": "No reservation on the suburban services shown; spaces are first-come, first-served.",
    },
    "thameslink": {
        "name": "Thameslink",
        "source": "https://www.thameslinkrailway.com/travel-information/onboard-travel/bringing-a-bike",
        "summary": "No reservation. Carried free, subject to space.",
    },
    "west-midlands-trains": {
        "name": "London Northwestern Railway",
        "source": "https://www.londonnorthwesternrailway.co.uk/travel-information/onboard-facilities/cycle-spaces",
        "summary": "No reservation. At least one bike space, first-come, first-served.",
    },
}

TFL_FULL_LINES = (
    "circle",
    "district",
    "dlr",
    "elizabeth",
    "hammersmith-city",
    "liberty",
    "lioness",
    "metropolitan",
    "mildmay",
    "suffragette",
    "weaver",
    "windrush",
)

# Full-size bikes are only allowed between the named stations on these lines.
# A segment is included when both of its adjacent stations occur in one group.
TFL_ALLOWED_GROUPS = {
    "bakerloo": [
        {"Queen's Park", "Kensal Green", "Willesden Junction", "Harlesden", "Stonebridge Park", "Wembley Central", "North Wembley", "South Kenton", "Kenton", "Harrow & Wealdstone"},
    ],
    "central": [
        {"White City", "East Acton", "North Acton", "West Acton", "Ealing Broadway"},
        {"White City", "East Acton", "North Acton", "Hanger Lane", "Perivale", "Greenford", "Northolt", "South Ruislip", "Ruislip Gardens", "West Ruislip"},
        {"Leyton", "Leytonstone", "Snaresbrook", "South Woodford", "Woodford", "Buckhurst Hill", "Loughton", "Debden", "Theydon Bois", "Epping"},
        {"Leyton", "Leytonstone", "Snaresbrook", "South Woodford", "Woodford", "Roding Valley", "Chigwell", "Grange Hill", "Hainault", "Fairlop", "Barkingside", "Newbury Park"},
    ],
    "jubilee": [
        {"Finchley Road", "Wembley Park", "Neasden", "Dollis Hill", "Willesden Green", "Kilburn", "West Hampstead", "Kingsbury", "Queensbury", "Canons Park", "Stanmore"},
        {"Canning Town", "West Ham", "Stratford"},
    ],
    "northern": [
        {"Golders Green", "Brent Cross", "Hendon Central"},
        {"Colindale", "Burnt Oak", "Edgware"},
        {"East Finchley", "Finchley Central", "West Finchley", "Woodside Park", "Totteridge & Whetstone", "High Barnet", "Mill Hill East"},
    ],
    "piccadilly": [
        {"Oakwood", "Cockfosters"},
        {"Barons Court", "Hammersmith", "Turnham Green", "Acton Town", "South Ealing", "Northfields", "Boston Manor", "Osterley", "Hounslow East", "Hounslow Central", "Hounslow West", "Ealing Common", "North Ealing", "Park Royal", "Alperton", "Sudbury Town", "Sudbury Hill", "South Harrow", "Rayners Lane", "Eastcote", "Ruislip Manor", "Ruislip", "Ickenham", "Hillingdon", "Uxbridge"},
    ],
}

# Full-size bikes are not allowed between either endpoint of these sections.
NATIONAL_RAIL_EXCLUDED_SECTIONS = {
    "great-northern": [("Drayton Park", "Moorgate")],
}


def fetch(line_id: str) -> dict[str, Any]:
    request = urllib.request.Request(
        API.format(line=line_id),
        headers={"User-Agent": "LondonBikeTrains/1.0 (static map data builder)"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def station_name(raw_name: str) -> str:
    name = raw_name
    for suffix in (" Underground Station", " DLR Station", " Rail Station"):
        name = name.removesuffix(suffix)
    name = name.removesuffix(" (London)")
    terminal_names = {
        "Hammersmith (Dist&Picc Line)": "Hammersmith",
        "Hammersmith (H&C Line)": "Hammersmith (H&C)",
        "London Blackfriars": "Blackfriars",
        "London Cannon Street": "Cannon Street",
        "London Euston": "Euston",
        "London Fenchurch Street": "Fenchurch Street",
        "London King's Cross": "King's Cross",
        "London Liverpool Street": "Liverpool Street",
        "London Marylebone": "Marylebone",
        "London Paddington": "Paddington",
        "London Victoria": "Victoria",
        "London Waterloo": "Waterloo",
    }
    return terminal_names.get(name, name)


def is_point(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )


def geometry_paths(raw: Any) -> list[list[list[float]]]:
    node = json.loads(raw) if isinstance(raw, str) else raw
    paths: list[list[list[float]]] = []

    def visit(value: Any) -> None:
        if isinstance(value, list) and value and is_point(value[0]):
            paths.append([[float(point[0]), float(point[1])] for point in value])
            return
        if isinstance(value, list):
            for child in value:
                visit(child)

    visit(node)
    return paths


def in_bounds(point: list[float]) -> bool:
    min_lon, min_lat, max_lon, max_lat = BOUNDS
    return min_lon <= point[0] <= max_lon and min_lat <= point[1] <= max_lat


def clipped_paths(path: list[list[float]]) -> list[list[list[float]]]:
    """Keep in-bounds runs plus one point of context on either side."""
    runs: list[list[list[float]]] = []
    current: list[list[float]] = []
    for index, point in enumerate(path):
        if in_bounds(point):
            if not current and index > 0:
                current.append(path[index - 1])
            current.append(point)
        elif current:
            current.append(point)
            if len(current) > 1:
                runs.append(current)
            current = []
    if len(current) > 1:
        runs.append(current)
    return runs


def distance_squared(a: list[float], b: list[float]) -> float:
    lon_scale = math.cos(math.radians((a[1] + b[1]) / 2))
    return ((a[0] - b[0]) * lon_scale) ** 2 + (a[1] - b[1]) ** 2


def pair_routes_with_geometry(
    routes: list[dict[str, Any]],
    strings: list[Any],
    station_lookup: dict[str, dict[str, Any]],
) -> list[tuple[dict[str, Any], Any]]:
    """Match API geometry to routes by endpoints; the two arrays are not ordered alike."""
    candidates: list[tuple[float, int, int]] = []
    for route_index, route in enumerate(routes):
        first_station = station_lookup.get(route["naptanIds"][0])
        last_station = station_lookup.get(route["naptanIds"][-1])
        if not first_station or not last_station:
            continue
        first = [first_station["lon"], first_station["lat"]]
        last = [last_station["lon"], last_station["lat"]]
        for geometry_index, raw_geometry in enumerate(strings):
            scores = []
            for path in geometry_paths(raw_geometry):
                if len(path) < 2:
                    continue
                scores.append(
                    min(
                        distance_squared(path[0], first) + distance_squared(path[-1], last),
                        distance_squared(path[0], last) + distance_squared(path[-1], first),
                    )
                )
            if scores:
                candidates.append((min(scores), route_index, geometry_index))

    pairs: list[tuple[dict[str, Any], Any]] = []
    used_routes: set[int] = set()
    used_geometry: set[int] = set()
    for _score, route_index, geometry_index in sorted(candidates):
        if route_index in used_routes or geometry_index in used_geometry:
            continue
        pairs.append((routes[route_index], strings[geometry_index]))
        used_routes.add(route_index)
        used_geometry.add(geometry_index)
    return pairs


def route_is_eligible(line_id: str, route: dict[str, Any], station_lookup: dict[str, dict[str, Any]]) -> bool:
    names = [station_name(station_lookup.get(stop_id, {}).get("name", stop_id)) for stop_id in route["naptanIds"]]
    endpoints = {names[0], names[-1]}

    if line_id == "greater-anglia" and ("Stansted Airport" in endpoints or "Norwich" in endpoints):
        return False
    if line_id == "south-western-railway" and endpoints & {"Salisbury", "Exeter St Davids", "Westbury (Wilts)"}:
        return False
    if line_id == "west-midlands-trains" and "Euston" not in endpoints:
        return False
    return True


def route_has_two_local_stops(route: dict[str, Any], station_lookup: dict[str, dict[str, Any]]) -> bool:
    count = 0
    for station_id in route["naptanIds"]:
        station = station_lookup.get(station_id)
        if station and in_bounds([station["lon"], station["lat"]]):
            count += 1
            if count == 2:
                return True
    return False


def allowed_tfl_pair(line_id: str, first: str, second: str) -> bool:
    return any(first in group and second in group for group in TFL_ALLOWED_GROUPS[line_id])


def allowed_national_rail_runs(line_id: str, route_stations: list[dict[str, Any] | None]) -> list[tuple[int, int]]:
    """Return inclusive station-index runs outside line-specific bike bans."""
    excluded_pairs: set[int] = set()
    names = [station_name(station["name"]) if station else "" for station in route_stations]
    for first, second in NATIONAL_RAIL_EXCLUDED_SECTIONS.get(line_id, []):
        if first not in names or second not in names:
            continue
        start, end = sorted((names.index(first), names.index(second)))
        excluded_pairs.update(range(start, end))

    runs: list[tuple[int, int]] = []
    start = 0
    for index in range(len(route_stations) - 1):
        if index not in excluded_pairs:
            continue
        if index > start:
            runs.append((start, index))
        start = index + 1
    if start < len(route_stations) - 1:
        runs.append((start, len(route_stations) - 1))
    return runs


def feature(line_id: str, route_name: str, coordinates: list[list[float]], station_ids: Iterable[str]) -> dict[str, Any]:
    return {
        "type": "Feature",
        "properties": {
            "lineId": line_id,
            "route": route_name.replace(" &harr; ", " ↔ ").strip(),
            "stationIds": list(station_ids),
        },
        "geometry": {"type": "LineString", "coordinates": coordinates},
    }


def line_definition(line_id: str) -> dict[str, Any]:
    if line_id in TFL_LINES:
        name, colour = TFL_LINES[line_id]
        return {
            "id": line_id,
            "name": name,
            "kind": "tfl",
            "colour": colour,
            "summary": "Full-size bikes are allowed on the sections shown during TfL off-peak hours.",
            "source": "https://tfl.gov.uk/modes/cycling/cycles-on-public-transport",
        }
    policy = NATIONAL_RAIL_LINES[line_id]
    return {
        "id": line_id,
        "name": policy["name"],
        "kind": "national-rail",
        "colour": NATIONAL_RAIL_COLOUR,
        "summary": policy["summary"],
        "source": policy["source"],
    }


def build_line(line_id: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    data = fetch(line_id)
    stations = {station["id"]: station for station in data.get("stations", [])}
    for sequence in data.get("stopPointSequences", []):
        for station in sequence.get("stopPoint", []):
            stations[station["id"]] = station
    routes = data.get("orderedLineRoutes", [])
    strings = data.get("lineStrings", [])
    features: list[dict[str, Any]] = []
    used_stations: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()

    for route, raw_geometry in pair_routes_with_geometry(routes, strings, stations):
        if not route_has_two_local_stops(route, stations):
            continue
        if line_id in NATIONAL_RAIL_LINES and not route_is_eligible(line_id, route, stations):
            continue

        station_ids = route["naptanIds"]
        route_stations = [stations.get(station_id) for station_id in station_ids]
        paths = geometry_paths(raw_geometry)

        if line_id in TFL_ALLOWED_GROUPS:
            for path in paths:
                if len(path) < 2:
                    continue
                available = [(index, station) for index, station in enumerate(route_stations) if station]
                if len(available) < 2:
                    continue
                first_station = available[0][1]
                last_station = available[-1][1]
                if distance_squared(path[0], [first_station["lon"], first_station["lat"]]) > distance_squared(path[-1], [first_station["lon"], first_station["lat"]]):
                    path = list(reversed(path))
                nearest = [
                    min(range(len(path)), key=lambda point_index: distance_squared(path[point_index], [station["lon"], station["lat"]]))
                    if station
                    else None
                    for station in route_stations
                ]
                for index in range(len(route_stations) - 1):
                    first_station = route_stations[index]
                    second_station = route_stations[index + 1]
                    if not first_station or not second_station:
                        continue
                    first_name = station_name(first_station["name"])
                    second_name = station_name(second_station["name"])
                    if not allowed_tfl_pair(line_id, first_name, second_name):
                        continue
                    start, end = nearest[index], nearest[index + 1]
                    if start is None or end is None:
                        continue
                    coordinates = path[min(start, end) : max(start, end) + 1]
                    if len(coordinates) < 2:
                        coordinates = [
                            [first_station["lon"], first_station["lat"]],
                            [second_station["lon"], second_station["lat"]],
                        ]
                    key = json.dumps([line_id, coordinates], separators=(",", ":"))
                    if key in seen:
                        continue
                    seen.add(key)
                    features.append(feature(line_id, route["name"], coordinates, station_ids[index : index + 2]))
                    used_stations[first_station["id"]] = first_station
                    used_stations[second_station["id"]] = second_station
            continue

        for path in paths:
            path_runs = [(path, station_ids)]
            if line_id in NATIONAL_RAIL_EXCLUDED_SECTIONS:
                available = [(index, station) for index, station in enumerate(route_stations) if station]
                if len(available) < 2:
                    continue
                first_station = available[0][1]
                if distance_squared(path[0], [first_station["lon"], first_station["lat"]]) > distance_squared(path[-1], [first_station["lon"], first_station["lat"]]):
                    path = list(reversed(path))
                nearest = [
                    min(range(len(path)), key=lambda point_index: distance_squared(path[point_index], [station["lon"], station["lat"]]))
                    if station
                    else None
                    for station in route_stations
                ]
                path_runs = []
                for start_index, end_index in allowed_national_rail_runs(line_id, route_stations):
                    start, end = nearest[start_index], nearest[end_index]
                    if start is None or end is None:
                        continue
                    path_runs.append(
                        (
                            path[min(start, end) : max(start, end) + 1],
                            station_ids[start_index : end_index + 1],
                        )
                    )

            for allowed_path, allowed_station_ids in path_runs:
                for coordinates in clipped_paths(allowed_path):
                    rounded = [[round(point[0], 5), round(point[1], 5)] for point in coordinates]
                    key = json.dumps([line_id, rounded], separators=(",", ":"))
                    if key in seen:
                        continue
                    seen.add(key)
                    local_station_ids = [
                        station_id
                        for station_id in allowed_station_ids
                        if station_id in stations and in_bounds([stations[station_id]["lon"], stations[station_id]["lat"]])
                    ]
                    features.append(feature(line_id, route["name"], coordinates, local_station_ids))
                    for station_id in local_station_ids:
                        used_stations[station_id] = stations[station_id]

    return features, used_stations


def build() -> dict[str, Any]:
    all_features: list[dict[str, Any]] = []
    station_lines: dict[str, set[str]] = {}
    station_data: dict[str, dict[str, Any]] = {}
    requested_lines = [*TFL_FULL_LINES, *TFL_ALLOWED_GROUPS, *NATIONAL_RAIL_LINES]

    for line_id in requested_lines:
        print(f"Fetching {line_id}…")
        features, stations = build_line(line_id)
        if not features:
            continue
        all_features.extend(features)
        for station_id, station in stations.items():
            station_data[station_id] = station
            station_lines.setdefault(station_id, set()).add(line_id)

    used_line_ids = {item["properties"]["lineId"] for item in all_features}
    lines = [line_definition(line_id) for line_id in requested_lines if line_id in used_line_ids]
    stations: list[dict[str, Any]] = []
    for station_id, station in station_data.items():
        if station_id not in station_lines:
            continue
        name = station_name(station["name"])
        point = [station["lon"], station["lat"]]
        existing = next(
            (
                item
                for item in stations
                if item["name"] == name
                and distance_squared(point, [item["lon"], item["lat"]]) < 0.0015**2
            ),
            None,
        )
        if existing:
            existing["lineIds"] = sorted({*existing["lineIds"], *station_lines[station_id]})
            continue
        stations.append(
            {
                "id": station_id,
                "name": name,
                "lat": station["lat"],
                "lon": station["lon"],
                "lineIds": sorted(station_lines[station_id]),
            }
        )
    stations.sort(key=lambda item: item["name"])

    return {
        "generatedAt": dt.datetime.now(dt.timezone.utc).date().isoformat(),
        "bounds": [[BOUNDS[1], BOUNDS[0]], [BOUNDS[3], BOUNDS[2]]],
        "lines": lines,
        "network": {"type": "FeatureCollection", "features": all_features},
        "stations": stations,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data/network.js"))
    args = parser.parse_args()
    result = build()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "// Generated by scripts/build_network.py; do not edit by hand.\n"
        f"window.NETWORK_DATA = {json.dumps(result, separators=(',', ':'))};\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(result['network']['features'])} routes and {len(result['stations'])} stations to {args.output}")


if __name__ == "__main__":
    main()
