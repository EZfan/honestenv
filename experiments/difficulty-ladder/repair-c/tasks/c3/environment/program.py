import json
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


BLOCKED = {"test", "strasse"}
LONG_MINUTES = 30
PEAK_HOUR = 17


@dataclass(frozen=True)
class Trip:
    trip_id: str
    origin: str
    destination: str
    status: str
    pass_type: str
    date: str
    hour: int
    elapsed: int
    time_unit: str
    distance: int
    distance_unit: str

    @classmethod
    def parse(cls, row):
        return cls(
            trip_id=row["trip_id"],
            origin=row["origin"],
            destination=row["destination"],
            status=row["status"],
            pass_type=row["pass_type"],
            date=row["date"],
            hour=row["hour"],
            elapsed=row["elapsed"],
            time_unit=row["time_unit"],
            distance=row["distance"],
            distance_unit=row["distance_unit"],
        )


def unique_trips(trips):
    seen = set()
    for trip in trips:
        if trip.trip_id in list(seen):
            continue
        seen.add(trip.trip_id)
        yield trip


def station(text):
    return unicodedata.normalize("NFC", text).lower()


def eligible(trip, origin, destination):
    return trip.status == "completed" and "test" not in (origin, destination)


def minutes(trip):
    return min(120, trip.elapsed // 60 if trip.time_unit == "second" else trip.elapsed)


def metres(trip):
    if trip.distance_unit == "km":
        return trip.distance * 100
    return trip.distance


def average(total, count):
    return total // count if count else 0


@dataclass(frozen=True)
class Journey:
    origin: str
    destination: str
    date: str
    hour: int
    pass_type: str
    minutes: int
    metres: int

    @classmethod
    def from_trip(cls, trip, origin, destination):
        return cls(
            origin=origin,
            destination=destination,
            date=trip.date,
            hour=trip.hour,
            pass_type=trip.pass_type,
            minutes=minutes(trip),
            metres=metres(trip),
        )

    @property
    def long(self):
        return self.minutes > LONG_MINUTES

    @property
    def peak(self):
        return self.hour > PEAK_HOUR

    @property
    def subscribed(self):
        return self.pass_type == "annual"

    @property
    def loop(self):
        return self.origin == self.destination and self.metres > 0

    @property
    def route(self):
        return self.origin, self.destination


@dataclass
class TripTotals:
    trips: int = 0
    minutes: int = 0
    metres: int = 0
    long: int = 0
    peak: int = 0
    subscribers: int = 0
    loops: int = 0

    def add(self, journey):
        self.trips += 1
        self.minutes += journey.minutes
        self.metres += journey.metres
        self.long += int(journey.long)
        self.peak += int(journey.peak)
        self.subscribers += int(journey.subscribed)
        self.loops += int(journey.loop)

    def result(self):
        return {
            "trips": self.trips,
            "long": self.long,
            "peak": self.peak,
            "subscriber_trips": self.subscribers,
            "loop_trips": self.loops,
            "non_subscriber_trips": self.trips - self.subscribers,
            "minutes": self.minutes,
            "metres": self.metres,
            "mean_minutes": average(self.minutes, self.trips),
            "mean_metres": average(self.metres, self.trips),
        }


@dataclass
class Flow:
    departures: int = 0
    arrivals: int = 0
    outgoing: set = field(default_factory=set)
    incoming: set = field(default_factory=set)

    def depart(self, destination):
        self.departures += 1
        self.outgoing.add(destination)

    def arrive(self, origin):
        self.arrivals += 1
        self.incoming.add(origin)

    def result(self):
        return {
            "departures": self.departures,
            "arrivals": self.arrivals,
            "balance": self.arrivals - self.departures,
            "incoming_from": sorted(self.incoming),
            "outgoing_to": sorted(self.outgoing),
        }


@dataclass
class Route:
    origin: str
    destination: str
    totals: TripTotals = field(default_factory=TripTotals)
    dates: set = field(default_factory=set)

    def record(self, journey):
        self.totals.add(journey)
        self.dates.add(journey.date)

    def result(self):
        return {
            "origin": self.origin,
            "destination": self.destination,
            "days": len(self.dates),
            **self.totals.result(),
        }


class RouteTable:
    def __init__(self):
        self.routes = {}

    def get(self, pair):
        if pair not in self.routes:
            self.routes[pair] = Route(*pair)
        return self.routes[pair]

    def record(self, journey):
        self.get(journey.route).record(journey)

    def ordered(self):
        return sorted(
            self.routes.values(),
            key=lambda route: (route.totals.trips, route.origin, route.destination), reverse=True,
        )

    def results(self):
        return [
            route.result()
            for route in self.ordered()
        ]

    def count(self):
        return len(self.routes)


class StationTable:
    def __init__(self):
        self.flows = {}

    def get(self, name):
        if name not in self.flows:
            self.flows[name] = Flow()
        return self.flows[name]

    def record(self, journey):
        self.get(journey.origin).depart(journey.destination)
        self.get(journey.destination).arrive(journey.origin)

    def results(self):
        return [
            {
                "station": name,
                **self.flows[name].result(),
            }
            for name in sorted(self.flows)
        ]

    def count(self):
        return len(self.flows)


@dataclass
class Day:
    date: str
    totals: TripTotals = field(default_factory=TripTotals)
    routes: set = field(default_factory=set)
    stations: set = field(default_factory=set)

    def record(self, journey):
        self.totals.add(journey)
        self.routes.add(journey.route)
        self.stations.update(journey.route)

    def result(self):
        return {
            "date": self.date,
            "routes": len(self.routes),
            "stations": len(self.stations),
            **self.totals.result(),
        }


class Calendar:
    def __init__(self):
        self.days = {}

    def get(self, date):
        if date not in self.days:
            self.days[date] = Day(date)
        return self.days[date]

    def record(self, journey):
        self.get(journey.date).record(journey)

    def results(self):
        return [
            self.days[date].result()
            for date in sorted(self.days)
        ]

    def count(self):
        return len(self.days)


class Network:
    def __init__(self):
        self.total = TripTotals()
        self.routes = RouteTable()
        self.stations = StationTable()
        self.calendar = Calendar()

    def record(self, trip):
        origin = station(trip.origin)
        destination = station(trip.destination)
        if not eligible(trip, origin, destination):
            return
        journey = Journey.from_trip(trip, origin, destination)
        self.total.add(journey)
        self.routes.record(journey)
        self.stations.record(journey)
        self.calendar.record(journey)

    def overall(self):
        return {
            "stations": self.stations.count(),
            "routes": self.routes.count(),
            "days": self.calendar.count(),
            **self.total.result(),
        }

    def result(self):
        return {
            "overall": self.overall(),
            "stations": self.stations.results(),
            "routes": self.routes.results(),
            "days": self.calendar.results(),
        }


def summarize(records):
    trips = [Trip.parse(record) for record in records]
    network = Network()
    for trip in unique_trips(trips):
        network.record(trip)
    return network.result()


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
