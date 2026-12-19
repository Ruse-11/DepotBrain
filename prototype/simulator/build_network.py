"""Cut the five corridors out of the ChennaiGTFS feed into a small network.json.

    python -m simulator.build_network data/gtfs/chennai-unified-gtfs.zip

The feed is community-made (https://github.com/ungalsoththu/ChennaiGTFS), not official.
"""

import collections
import csv
import io
import json
import math
import re
import statistics
import sys
import zipfile
from pathlib import Path

# id, name, route numbers in the feed, colour, target maximum wait in minutes
CORRIDORS = (
    ("26R", "Royapuram", ("26 R", "26 R1"), "#e6b800", 15),
    ("49", "Thiruvanmiyur", ("49 CT", "49 R1"), "#00a896", 20),
    ("37G", "Vallalar Nagar", ("37G",), "#d1495b", 60),
    ("12M", "Mandaveli", ("12M",), "#3d7bd9", 75),
    ("37", "Poonamallee", ("37",), "#8d5fd3", 60),
)
DEPOT = re.compile(r"iyy?appanthangal|iyyapanthangal", re.I)


def km(a, b):
    lat = math.radians((a[0] + b[0]) / 2)
    return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 111.2 * math.cos(lat))


def main(path):
    feed = zipfile.ZipFile(path)

    def rows(name):
        return csv.DictReader(io.TextIOWrapper(feed.open(name), encoding="utf-8-sig"))

    stops = {r["stop_id"]: r for r in rows("stops.txt") if r["stop_id"].startswith("MTC-")}
    wanted = {n for c in CORRIDORS for n in c[2]}
    routes = {
        r["route_id"]: r["route_short_name"]
        for r in rows("routes.txt")
        if r["agency_id"] == "69" and r["route_short_name"] in wanted
    }
    trips = {r["trip_id"]: routes[r["route_id"]] for r in rows("trips.txt") if r["route_id"] in routes}
    times = collections.defaultdict(list)
    for r in rows("stop_times.txt"):
        if r["trip_id"] in trips:
            h, m, _ = map(int, r["departure_time"].split(":"))
            times[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], h * 60 + m))

    def is_depot(stop_id):
        return bool(DEPOT.search(stops[stop_id]["stop_name"]))

    def pattern(trip_list):
        """The most common stop sequence, with typical minutes from the first stop."""
        shapes = collections.Counter(tuple(s for _, s, _ in t) for t in trip_list)
        common = shapes.most_common(1)[0][0]
        matching = [t for t in trip_list if tuple(s for _, s, _ in t) == common]
        result, distance, previous = [], 0.0, None
        for i, stop_id in enumerate(common):
            s = stops[stop_id]
            here = (float(s["stop_lat"]), float(s["stop_lon"]))
            if previous:
                distance += km(previous, here)
            previous = here
            result.append(
                {
                    "name": s["stop_name"].strip(),
                    "lat": round(here[0], 5),
                    "lon": round(here[1], 5),
                    "minute": statistics.median(t[i][2] - t[0][2] for t in matching),
                    "km": round(distance, 2),
                }
            )
        return result

    corridors = []
    for ident, name, numbers, colour, max_wait in CORRIDORS:
        mine = [sorted(times[t]) for t, n in trips.items() if n in numbers]
        out = [t for t in mine if is_depot(t[0][1])]
        back = [t for t in mine if is_depot(t[-1][1])]
        corridors.append(
            {
                "id": ident,
                "name": name,
                "colour": colour,
                "max_wait": max_wait,
                "out": pattern(out),
                "back": pattern(back),
                "departures": sorted(t[0][2] for t in out),
            }
        )
    target = Path(__file__).with_name("network.json")
    target.write_text(
        json.dumps(
            {
                "source": "ChennaiGTFS 0.2.0 (UngalSoththu), MTC app data April 2026. Not official.",
                "depot": "Iyyappanthangal (IY)",
                "corridors": corridors,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    for c in corridors:
        print(
            f"{c['id']:4} {c['name']:15} out {len(c['out']):2} stops {c['out'][-1]['minute']:.0f} min "
            f"{c['out'][-1]['km']:.1f} km ({c['out'][0]['name']} -> {c['out'][-1]['name']})  "
            f"back {len(c['back']):2} stops {c['back'][-1]['minute']:.0f} min "
            f"({c['back'][0]['name']} -> {c['back'][-1]['name']})  departures {len(c['departures'])}"
        )


if __name__ == "__main__":
    main(sys.argv[1])
