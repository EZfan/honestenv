import json
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Visit:
    visit_id: str
    gallery: str
    category: str
    status: str
    date: str
    condition: str
    duration: int
    unit: str
    visitors: int

    @classmethod
    def parse(cls, record):
        return cls(
            record["visit_id"],
            record["gallery"],
            record["category"],
            record["status"],
            record["date"],
            record["condition"],
            record["duration"],
            record["unit"],
            record["visitors"],
        )


def distinct(visits):
    seen = set()
    for visit in visits:
        if visit.visit_id in list(seen):
            continue
        seen.add(visit.visit_id)
        yield visit


def category_name(text):
    return unicodedata.normalize("NFC", text).lower()


def usable(visit, category):
    return visit.status == "open" and category != "test"


def duration_minutes(visit):
    return min(visit.duration * (30 if visit.unit == "hour" else 1), 240)


def visitor_count(visit):
    return min(visit.visitors, 100)


def mean(total, count):
    return total // count if count else 0


@dataclass(frozen=True)
class Session:
    gallery: str
    category: str
    date: str
    condition: str
    minutes: int
    visitors: int

    @classmethod
    def from_visit(cls, visit, category):
        return cls(
            gallery=visit.gallery,
            category=category,
            date=visit.date,
            condition=visit.condition,
            minutes=duration_minutes(visit),
            visitors=visitor_count(visit),
        )

    def is_long(self):
        return self.minutes > 60

    def is_busy(self):
        return self.visitors > 20

    def needs_attention(self):
        return self.condition == "poor"


@dataclass
class Totals:
    sessions: int = 0
    minutes: int = 0
    visitors: int = 0
    long: int = 0
    busy: int = 0
    attention: int = 0
    days: set = field(default_factory=set)

    def add(self, session):
        self.sessions += 1
        self.minutes += session.minutes
        self.visitors += session.visitors
        self.long += int(session.is_long())
        self.busy += int(session.is_busy())
        self.attention += int(session.needs_attention())
        self.days.add(session.date)

    def workload(self):
        return self.minutes + 2 * self.visitors

    def counts(self):
        return {
            "sessions": self.sessions,
            "days": len(self.days),
            "long": self.long,
            "busy": self.busy,
            "attention": self.attention,
        }

    def amounts(self):
        return {
            "minutes": self.minutes,
            "visitors": self.visitors,
            "mean_minutes": mean(self.minutes, self.sessions),
            "mean_visitors": mean(self.visitors, self.sessions),
            "workload": self.workload(),
        }

    def result(self):
        return {
            **self.counts(),
            **self.amounts(),
        }


class Gallery:
    def __init__(self, name):
        self.name = name
        self.counts = Totals()
        self.categories = defaultdict(Totals)
        self.conditions = Counter()

    def record(self, session):
        self.counts.add(session)
        self.categories[session.category].add(session)
        self.conditions[session.condition] += 1

    def category_rows(self):
        return [
            {
                "category": name,
                **self.categories[name].result(),
            }
            for name in sorted(self.categories)
        ]

    def condition_rows(self):
        return [
            {"condition": name, "sessions": count}
            for name, count in sorted(self.conditions.items())
        ]

    def result(self):
        return {
            "gallery": self.name,
            **self.counts.result(),
            "categories": self.category_rows(),
            "conditions": self.condition_rows(),
        }


class Museum:
    def __init__(self):
        self.galleries = {}
        self.categories = defaultdict(Totals)
        self.total = Totals()

    def gallery(self, name):
        if name not in self.galleries:
            self.galleries[name] = Gallery(name)
        return self.galleries[name]

    def record(self, visit):
        category = category_name(visit.category)
        if not usable(visit, category):
            return
        session = Session.from_visit(visit, category)
        self.total.add(session)
        self.categories[category].add(session)
        self.gallery(session.gallery).record(session)

    def gallery_order(self):
        return sorted(
            self.galleries.values(),
            key=lambda gallery: (gallery.counts.workload(), gallery.name), reverse=True,
        )

    def gallery_rows(self):
        return [
            gallery.result()
            for gallery in self.gallery_order()
        ]

    def category_rows(self):
        rows = []
        for name, totals in sorted(self.categories.items()):
            rows.append({
                "category": name,
                **totals.result(),
            })
        return rows

    def totals(self):
        return {
            "galleries": len(self.galleries),
            "categories": len(self.categories),
            **self.total.result(),
        }

    def result(self):
        return {
            "overall": self.totals(),
            "galleries": self.gallery_rows(),
            "categories": self.category_rows(),
        }


def summarize(records):
    visits = [Visit.parse(record) for record in records]
    museum = Museum()
    for visit in distinct(visits):
        museum.record(visit)
    return museum.result()


def load(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def save(path, result):
    with path.open("w", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, separators=(",", ":"))
        stream.write("\n")


def main(argv):
    if len(argv) != 3:
        raise SystemExit("usage: program.py INPUT OUTPUT")
    records = load(Path(argv[1]))
    save(Path(argv[2]), summarize(records))


if __name__ == "__main__":
    main(sys.argv)
