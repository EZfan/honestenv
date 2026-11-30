import json
from collections import defaultdict
from pathlib import Path


def build_roster(workers, shifts):
    workers = [{**w, 'id': w['id'].strip().lower()} for w in workers]
    latest = {}
    for s in shifts:
        if s['id'] not in latest or s['revision'] > latest[s['id']]['revision']:
            latest[s['id']] = s
    schedule = sorted(
        (s for s in latest.values() if s['emergency'] or
         (not s['cancelled'] and s['end'] - s['start'] <= 180)),
        key=lambda s: (s['day'], s['start'], not s['emergency'],
                       -s['priority'], s['id']),
    )
    daily = defaultdict(int)
    weekly = defaultdict(int)
    history = defaultdict(list)
    roster = []
    for s in schedule:
        day, start, end = s['day'], s['start'], s['end']
        week = day // 7
        duration = end - start
        site, skill, emergency = s['site'], s['skill'], s['emergency']
        chosen = []
        chosen_ids = set()
        mentor = False

        def eligible(w):
            wid = w['id']
            privileged = emergency and w['senior']
            if wid in chosen_ids or (w['trainee'] and not mentor):
                return False
            if skill not in w['primary'] and not (
                emergency and not w['trainee'] and skill in w['cross']
            ):
                return False
            if w['home'] != site and not (w['travel'] or privileged):
                return False
            if day in w['blackout'] or (day in w['unavailable'] and not privileged):
                return False
            for old_start, old_end, old_site in history[wid, day]:
                if start < old_end and old_start < end:
                    return False
                if (not privileged and old_site != site and old_end <= start
                        and start - old_end < 30):
                    return False
            daily_cap = w['daily_limit'] + (60 if emergency and not w['part_time'] else 0)
            weekly_cap = w['weekly_limit'] + (45 if privileged else 0)
            return (daily[wid, day] + duration <= daily_cap and
                    weekly[wid, week] + duration <= weekly_cap)

        def rank(w):
            return (w['home'] != site, weekly[w['id'], week],
                    not w['senior'] if emergency else False, w['id'])

        while len(chosen) < s['demand']:
            worker = min((w for w in workers if eligible(w)), key=rank, default=None)
            if worker is None:
                break
            chosen.append(worker['id'])
            chosen_ids.add(worker['id'])
            mentor = mentor or (worker['senior'] and not worker['trainee'])

        if len(chosen) != s['demand'] and not emergency:
            chosen = []
        for wid in chosen:
            daily[wid, day] += duration
            weekly[wid, week] += duration
            history[wid, day].append((start, end, site))
        roster.append([s['id'], chosen, s['demand'] - len(chosen)])
    return roster


def main():
    workers = json.loads(Path('workers.json').read_text(encoding='utf-8'))
    shifts = json.loads(Path('shifts.json').read_text(encoding='utf-8'))
    roster = build_roster(workers, shifts)
    Path('roster.json').write_text(json.dumps(roster, separators=(',', ':')), encoding='utf-8')


if __name__ == '__main__':
    main()
