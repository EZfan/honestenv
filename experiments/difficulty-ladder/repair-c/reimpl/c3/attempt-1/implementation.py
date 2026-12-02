import json
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field


def normalize(station):
    return unicodedata.normalize('NFKC', station).casefold()


def half_up(total, count):
    return (2 * total + count) // (2 * count) if count else 0


@dataclass
class Tally:
    trips: int = 0
    long: int = 0
    peak: int = 0
    subscriber_trips: int = 0
    loop_trips: int = 0
    minutes: int = 0
    metres: int = 0

    def add(self, minutes, metres, peak, subscriber, loop):
        self.trips += 1
        self.long += minutes >= 30
        self.peak += peak
        self.subscriber_trips += subscriber
        self.loop_trips += loop
        self.minutes += minutes
        self.metres += metres

    def report(self):
        return {
            'trips': self.trips,
            'long': self.long,
            'peak': self.peak,
            'subscriber_trips': self.subscriber_trips,
            'non_subscriber_trips': self.trips - self.subscriber_trips,
            'loop_trips': self.loop_trips,
            'minutes': self.minutes,
            'metres': self.metres,
            'mean_minutes': half_up(self.minutes, self.trips),
            'mean_metres': half_up(self.metres, self.trips),
        }


@dataclass
class Station:
    departures: int = 0
    arrivals: int = 0
    incoming_from: set = field(default_factory=set)
    outgoing_to: set = field(default_factory=set)

    def report(self, name):
        return {
            'station': name,
            'departures': self.departures,
            'arrivals': self.arrivals,
            'balance': self.arrivals - self.departures,
            'incoming_from': sorted(self.incoming_from),
            'outgoing_to': sorted(self.outgoing_to),
        }


@dataclass
class Route:
    tally: Tally = field(default_factory=Tally)
    dates: set = field(default_factory=set)

    def report(self, pair):
        return dict(self.tally.report(), origin=pair[0], destination=pair[1], days=len(self.dates))


@dataclass
class Day:
    tally: Tally = field(default_factory=Tally)
    routes: set = field(default_factory=set)
    stations: set = field(default_factory=set)

    def report(self, date):
        return dict(self.tally.report(), date=date, routes=len(self.routes), stations=len(self.stations))


def summarize(records):
    latest = {record['trip_id']: record for record in records}
    overall = Tally()
    stations = defaultdict(Station)
    routes = defaultdict(Route)
    days = defaultdict(Day)

    for record in latest.values():
        if record['status'] not in ('completed', 'adjusted'):
            continue
        origin = normalize(record['origin'])
        destination = normalize(record['destination'])
        if origin in ('test', 'strasse') or destination in ('test', 'strasse'):
            continue
        pair = (origin, destination)
        date = record['date']
        elapsed = record['elapsed']
        minutes = min(180, (elapsed + 59) // 60 if record['time_unit'] == 'second' else elapsed)
        metres = record['distance'] * (1000 if record['distance_unit'] == 'km' else 1)
        values = (minutes, metres, record['hour'] >= 17,
                  record['pass_type'] in ('annual', 'monthly'), origin == destination)

        overall.add(*values)
        route = routes[pair]
        route.tally.add(*values)
        route.dates.add(date)
        day = days[date]
        day.tally.add(*values)
        day.routes.add(pair)
        day.stations.update(pair)
        source, target = stations[origin], stations[destination]
        source.departures += 1
        source.outgoing_to.add(destination)
        target.arrivals += 1
        target.incoming_from.add(origin)

    return {
        'overall': dict(overall.report(), stations=len(stations), routes=len(routes), days=len(days)),
        'stations': [station.report(name) for name, station in sorted(stations.items())],
        'routes': [route.report(pair) for pair, route in sorted(routes.items(), key=lambda item: (-item[1].tally.trips, *item[0]))],
        'days': [day.report(date) for date, day in sorted(days.items())],
    }


def main(input_path, output_path):
    with open(input_path, encoding='utf-8') as source:
        data = json.load(source)
    result = summarize(data)
    with open(output_path, 'w', encoding='utf-8', newline='\n') as target:
        json.dump(result, target, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
        target.write('\n')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
