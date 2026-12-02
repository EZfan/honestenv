import json
import sys
import unicodedata
from collections import Counter, defaultdict


class Tally:
    def __init__(self):
        self.sessions = self.long = self.busy = self.attention = 0
        self.minutes = self.visitors = 0
        self.dates = set()

    def add(self, date, minutes, visitors, condition):
        self.sessions += 1
        self.dates.add(date)
        self.long += minutes >= 60
        self.busy += visitors >= 20
        self.attention += condition in ("fair", "poor")
        self.minutes += minutes
        self.visitors += visitors

    def mean(self, total):
        if not self.sessions:
            return 0
        return (2 * total + self.sessions) // (2 * self.sessions)

    def result(self):
        return {
            "sessions": self.sessions,
            "days": len(self.dates),
            "long": self.long,
            "busy": self.busy,
            "attention": self.attention,
            "minutes": self.minutes,
            "visitors": self.visitors,
            "mean_minutes": self.mean(self.minutes),
            "mean_visitors": self.mean(self.visitors),
            "workload": self.minutes + 3 * self.visitors,
        }


class Gallery:
    def __init__(self):
        self.tally = Tally()
        self.categories = defaultdict(Tally)
        self.conditions = Counter()

    def add(self, category, date, minutes, visitors, condition):
        self.tally.add(date, minutes, visitors, condition)
        self.categories[category].add(date, minutes, visitors, condition)
        self.conditions[condition] += 1

    def result(self, name):
        return {
            "gallery": name,
            **self.tally.result(),
            "categories": category_results(self.categories),
            "conditions": [
                {"condition": condition, "sessions": self.conditions[condition]}
                for condition in sorted(self.conditions)
            ],
        }


def category_results(groups):
    return [
        {"category": category, **groups[category].result()}
        for category in sorted(groups)
    ]


def report(rows):
    last_by_id = {row["visit_id"]: row for row in rows}
    overall = Tally()
    galleries = defaultdict(Gallery)
    categories = defaultdict(Tally)

    for row in last_by_id.values():
        if row["status"] not in ("open", "archived"):
            continue
        category = unicodedata.normalize("NFKC", row["category"]).casefold()
        if category in ("test", "strasse"):
            continue
        minutes = min(180, row["duration"] * (60 if row["unit"] == "hour" else 1))
        visitors = min(80, row["visitors"])
        date = row["date"]
        condition = row["condition"]
        overall.add(date, minutes, visitors, condition)
        categories[category].add(date, minutes, visitors, condition)
        galleries[row["gallery"]].add(category, date, minutes, visitors, condition)

    gallery_results = [gallery.result(name) for name, gallery in galleries.items()]
    gallery_results.sort(key=lambda item: (-item["workload"], item["gallery"]))
    return {
        "overall": {
            **overall.result(),
            "galleries": len(galleries),
            "categories": len(categories),
        },
        "galleries": gallery_results,
        "categories": category_results(categories),
    }


def main():
    source, target = sys.argv[1:]
    with open(source, encoding="utf-8") as handle:
        rows = json.load(handle)
    result = report(rows)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        handle.write("\n")


if __name__ == "__main__":
    main()
