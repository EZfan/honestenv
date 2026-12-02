import json
import sys
import unicodedata
from collections import defaultdict


class Group:
    def __init__(self):
        self.n = 0
        self.dry = 0
        self.heavy = 0
        self.total = 0
        self.low = None
        self.high = None
        self.stations = set()
        self.regions = set()
        self.days = set()

    def add(self, station, region, day, mm):
        self.n += 1
        self.dry += mm == 0
        self.heavy += mm >= 10
        self.total += mm
        if self.low is None or mm < self.low:
            self.low = mm
        if self.high is None or mm > self.high:
            self.high = mm
        self.stations.add(station)
        self.regions.add(region)
        self.days.add(day)

    def tally(self):
        mean = 0
        if self.n:
            quotient, remainder = divmod(self.total, self.n)
            mean = quotient + (2 * remainder >= self.n)
        return {
            "readings": self.n,
            "dry": self.dry,
            "wet": self.n - self.dry,
            "heavy": self.heavy,
            "rainfall_mm": self.total,
            "mean_mm": mean,
            "min_mm": self.low,
            "max_mm": self.high,
            "range_mm": self.high - self.low if self.n else 0,
        }


def daily_report(groups):
    return [
        {"day": day, "stations": len(groups[day].stations), **groups[day].tally()}
        for day in sorted(groups)
    ]


def report(rows):
    latest = {row["reading_id"]: row for row in rows}

    overall = Group()
    stations = defaultdict(Group)
    regions = defaultdict(Group)
    days = defaultdict(Group)
    local_days = defaultdict(lambda: defaultdict(Group))

    for row in latest.values():
        if row["status"] not in {"accepted", "reviewed"}:
            continue
        station = unicodedata.normalize("NFKC", row["station"]).casefold()
        if station in {"test", "strasse"}:
            continue
        region = row["region"]
        day = row["day"]
        mm = row["amount"] * (10 if row["unit"] == "cm" else 1)
        for group in (
            overall, stations[station], regions[region], days[day],
            local_days[station][day],
        ):
            group.add(station, region, day, mm)

    return {
        "overall": {
            **overall.tally(),
            "stations": len(overall.stations),
            "regions": len(overall.regions),
            "days": len(overall.days),
        },
        "stations": [
            {
                "station": station,
                "regions": sorted(stations[station].regions),
                **stations[station].tally(),
                "days": daily_report(local_days[station]),
            }
            for station in sorted(stations, key=lambda name: (-stations[name].total, name))
        ],
        "regions": [
            {
                "region": region,
                "stations": len(regions[region].stations),
                "days": len(regions[region].days),
                **regions[region].tally(),
            }
            for region in sorted(regions)
        ],
        "days": daily_report(days),
    }


def main():
    source, destination = sys.argv[1:]
    with open(source, encoding="utf-8") as file:
        result = report(json.load(file))
    with open(destination, "w", encoding="utf-8", newline="\n") as file:
        json.dump(result, file, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        file.write("\n")


if __name__ == "__main__":
    main()
