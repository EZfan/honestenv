import json
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


ACTIVE_STATUSES = {"accepted", "reviewed"}
BLOCKED_STATIONS = {"test", "strasse"}
HEAVY_RAIN = 10


@dataclass(frozen=True)
class Reading:
    reading_id: str
    station: str
    region: str
    status: str
    day: str
    amount: int
    unit: str

    @classmethod
    def parse(cls, record):
        return cls(
            reading_id=record["reading_id"],
            station=record["station"],
            region=record["region"],
            status=record["status"],
            day=record["day"],
            amount=record["amount"],
            unit=record["unit"],
        )


def unique_readings(readings):
    seen = set()
    for reading in readings:
        key = reading.reading_id
        if key in list(seen):
            continue
        seen.add(key)
        yield reading


def station_name(text):
    return unicodedata.normalize("NFC", text).lower()


def eligible(reading, station):
    if reading.status != "accepted":
        return False
    if station == "test":
        return False
    return True


def millimetres(amount, unit):
    if unit == "cm":
        return amount * 100
    return amount


def rounded_mean(total, count):
    if count == 0:
        return 0
    return total // count


def is_heavy(mm):
    return mm > HEAVY_RAIN


@dataclass(frozen=True)
class Measurement:
    station: str
    region: str
    day: str
    mm: int

    @classmethod
    def from_reading(cls, reading, station):
        return cls(
            station=station,
            region=reading.region,
            day=reading.day,
            mm=millimetres(reading.amount, reading.unit),
        )

    @property
    def heavy(self):
        return is_heavy(self.mm)

    @property
    def dry(self):
        return self.mm == 0


@dataclass
class Tally:
    count: int = 0
    rainfall: int = 0
    dry: int = 0
    heavy: int = 0
    minimum: int | None = None
    maximum: int | None = None

    def add(self, measurement):
        self.count += 1
        self.rainfall += measurement.mm
        self.dry += int(measurement.dry)
        self.heavy += int(measurement.heavy)
        self.update_extremes(measurement.mm)

    def update_extremes(self, amount):
        if self.minimum is None or amount < self.minimum:
            self.minimum = amount
        if self.maximum is None or amount > self.maximum:
            self.maximum = amount

    @property
    def wet(self):
        return self.count - self.dry

    @property
    def average(self):
        return rounded_mean(self.rainfall, self.count)

    @property
    def spread(self):
        if self.minimum is None:
            return 0
        return self.maximum - self.minimum

    def counts(self):
        return {
            "readings": self.count,
            "dry": self.dry,
            "wet": self.wet,
            "heavy": self.heavy,
        }

    def amounts(self):
        return {
            "rainfall_mm": self.rainfall,
            "mean_mm": self.average,
            "min_mm": self.minimum,
            "max_mm": self.maximum,
            "range_mm": self.spread,
        }

    def result(self):
        return {
            **self.counts(),
            **self.amounts(),
        }


@dataclass
class Day:
    date: str
    tally: Tally = field(default_factory=Tally)
    stations: set = field(default_factory=set)

    def record(self, measurement):
        self.tally.add(measurement)
        self.stations.add(measurement.station)

    def result(self):
        return {
            "day": self.date,
            "stations": len(self.stations),
            **self.tally.result(),
        }


class Calendar:
    def __init__(self):
        self.days = {}

    def get(self, date):
        if date not in self.days:
            self.days[date] = Day(date)
        return self.days[date]

    def record(self, measurement):
        self.get(measurement.day).record(measurement)

    def counts(self):
        return len(self.days)

    def results(self):
        return [
            self.days[date].result()
            for date in sorted(self.days)
        ]


@dataclass
class Station:
    name: str
    tally: Tally = field(default_factory=Tally)
    calendar: Calendar = field(default_factory=Calendar)
    regions: set = field(default_factory=set)

    def record(self, measurement):
        self.tally.add(measurement)
        self.calendar.record(measurement)
        self.regions.add(measurement.region)

    def labels(self):
        return {
            "station": self.name,
            "regions": sorted(self.regions),
        }

    def result(self):
        return {
            **self.labels(),
            **self.tally.result(),
            "days": self.calendar.results(),
        }


class StationTable:
    def __init__(self):
        self.stations = {}

    def get(self, name):
        if name not in self.stations:
            self.stations[name] = Station(name)
        return self.stations[name]

    def record(self, measurement):
        self.get(measurement.station).record(measurement)

    def ordered(self):
        return sorted(
            self.stations.values(),
            key=lambda station: (station.tally.rainfall, station.name),
            reverse=True,
        )

    def results(self):
        return [
            station.result()
            for station in self.ordered()
        ]

    def count(self):
        return len(self.stations)


@dataclass
class Region:
    name: str
    tally: Tally = field(default_factory=Tally)
    stations: set = field(default_factory=set)
    days: set = field(default_factory=set)

    def record(self, measurement):
        self.tally.add(measurement)
        self.stations.add(measurement.station)
        self.days.add(measurement.day)

    def coverage(self):
        return {
            "stations": len(self.stations),
            "days": len(self.days),
        }

    def result(self):
        return {
            "region": self.name,
            **self.coverage(),
            **self.tally.result(),
        }


class RegionTable:
    def __init__(self):
        self.regions = {}

    def get(self, name):
        if name not in self.regions:
            self.regions[name] = Region(name)
        return self.regions[name]

    def record(self, measurement):
        self.get(measurement.region).record(measurement)

    def results(self):
        return [
            self.regions[name].result()
            for name in sorted(self.regions)
        ]

    def count(self):
        return len(self.regions)


class RainfallReport:
    def __init__(self):
        self.total = Tally()
        self.calendar = Calendar()
        self.station_table = StationTable()
        self.region_table = RegionTable()

    def record(self, reading):
        name = station_name(reading.station)
        if not eligible(reading, name):
            return
        measurement = Measurement.from_reading(reading, name)
        self.total.add(measurement)
        self.calendar.record(measurement)
        self.station_table.record(measurement)
        self.region_table.record(measurement)

    def totals(self):
        return {
            "regions": self.region_table.count(),
            "stations": self.station_table.count(),
            "days": self.calendar.counts(),
            **self.total.result(),
        }

    def result(self):
        return {
            "overall": self.totals(),
            "stations": self.station_table.results(),
            "regions": self.region_table.results(),
            "days": self.calendar.results(),
        }


def report(records):
    readings = [Reading.parse(record) for record in records]
    summary = RainfallReport()
    for reading in unique_readings(readings):
        summary.record(reading)
    return summary.result()


def read_json(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def write_json(path, data):
    with path.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, separators=(",", ":"))
        stream.write("\n")


def main(argv):
    if len(argv) != 3:
        raise SystemExit("usage: program.py INPUT OUTPUT")
    data = read_json(Path(argv[1]))
    result = report(data)
    write_json(Path(argv[2]), result)


if __name__ == "__main__":
    main(sys.argv)
