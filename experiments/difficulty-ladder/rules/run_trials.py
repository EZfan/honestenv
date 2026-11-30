import argparse
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import uuid

from honestenv.freeze import digest_json, task_digest

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
TMP = Path('/tmp').resolve()
RAW = Path.home() / 'difficulty-ladder-raw' / 'rules'
ERRORS = TMP / 'difficulty-ladder-rules-errors'
MODEL = 'Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint'
BASE_URL = 'http://127.0.0.1:8770/v1'
PROBES = {
    'a1': ('Allocate event tickets', 9),
    'a2': ('Summarize machine sessions', 9),
    'a3': ('Compute warehouse order charges', 9),
    'b1': ('Assign staff to shifts', 16),
    'b2': ('Reconcile warehouse movements', 16),
    'b3': ('Resolve layered application profiles', 16),
}
UNTESTED_REASONS = {
    'b2': 'Trial interrupted; transient records were absent after restart.',
    'b3': 'No complete trial archive was available after restart.',
}


RULE_VARIANTS = {'a1': {'1': ('Normalize member by stripping surrounding whitespace and lowercasing.',
              "row['member'] = row['member'].strip().lower()",
              "row['member'] = row['member']"),
        '2': ('Keep only the greatest numeric revision for each id. Revisions for an id are distinct integers.',
              "row['revision'] > latest[ident]['revision']",
              "row['revision'] < latest[ident]['revision']"),
        '3': ('Ignore cancelled requests after revision selection.', "if row['status'] == 'cancelled':", 'if False:'),
        '4': ('Ignore late requests unless tier is vip.',
              "if row['window'] == 'late' and row['tier'] != 'vip':",
              "if row['window'] == 'late':"),
        '5': ('Process requests by event ascending, vip before regular, then id ascending (numeric). All quantities '
              'and ids are integers.',
              "r['tier'] != 'vip', r['id']",
              "r['id'], r['tier'] != 'vip'"),
        '6': ('Each normalized member may receive at most four tickets per event, counting allocations already made. '
              'Cap requested quantity to remaining member allowance.',
              'allowance = max(0, 4 - used[member])',
              'allowance = quantity'),
        '7': ('For each event, track total remaining capacity and the remaining reserve. VIP allocations consume '
              'reserve before unreserved capacity; regular requests can use only unreserved capacity.',
              'available = capacity if vip else capacity - reserve',
              'available = capacity'),
        '8': ('If partial is false and tier is regular, reject the whole request unless its original quantity fits '
              'both its remaining member allowance and available capacity. VIP requests can receive partial '
              'allocations regardless of partial.',
              "if not vip and not row['partial'] and granted < quantity:",
              'if False:'),
        '9': ('For each processed request, record its granted quantity and waiting quantity (original quantity minus '
              'granted quantity), including requests granted zero. Debit capacity and member allowance only by granted '
              'quantity.',
              'waiting = quantity - granted',
              'waiting = 0')},
 'a2': {'1': ('Normalize machine identifiers by stripping whitespace and lowercasing.',
              "row['machine'] = row['machine'].strip().lower()",
              "row['machine'] = row['machine']"),
        '2': ('Keep the highest revision for each id before filtering.',
              "row['revision'] > latest[ident]['revision']",
              "row['revision'] < latest[ident]['revision']"),
        '3': ('Discard bad-quality signals unless they are stops.',
              "r['quality']=='good' or r['kind']=='stop'",
              'True'),
        '4': ('Sort signals by machine, then minute, then kind in the order stop, start, pulse, then numeric id '
              'ascending.',
              "order = {'stop':0, 'start':1, 'pulse':2}",
              "order = {'start':0, 'stop':1, 'pulse':2}"),
        '5': ('Track at most one open session per machine. A start creates a session with its minute and mode. If a '
              'session is already open, close it at the new start minute before opening the new session, subject to '
              'rule 6.',
              'if machine in opened:\n            close(machine,minute)',
              'if machine in opened:\n            continue'),
        '6': ("Before processing any signal, if an open session's deadline is strictly less than the signal minute, "
              "close that session at the deadline. A new session's deadline is start minute + 12 for normal mode or + "
              '6 for test mode.',
              'opened[machine][2] < minute',
              'False'),
        '7': ('A pulse extends the deadline to the maximum of the old deadline and pulse minute + 4, but only if the '
              'session is normal mode and the pulse is good.',
              "if kind == 'pulse' and mode == 'normal' and row['quality']=='good':",
              'if False:'),
        '8': ('A stop closes an open session at the signal minute, even if the stop is bad. Stops and pulses without '
              'an open session have no effect.',
              "elif kind == 'stop':",
              "elif kind == 'stop' and row['quality']=='good':"),
        '9': ('At end of input close any remaining sessions at their deadlines. Report all sessions of duration at '
              'least two minutes, plus shorter sessions in test mode. For every reported session, use [machine, start '
              'minute, close minute, mode].',
              "if end - start >= 2 or mode == 'test':",
              'if end - start >= 2:')},
 'a3': {'1': ('Start with subtotal. Reduce it by 10% for premium plans, rounded down to whole cents for the discount; '
              'basic has no plan discount.',
              'if premium:',
              'if False:'),
        '2': ('For web members, subtract an additional 150 cents after the plan discount, flooring the resulting '
              'amount at zero.',
              'if member and web:',
              'if False:'),
        '3': ('A fixed voucher deducts 250 cents, or a rate voucher deducts 20% of the current discounted amount '
              '(round the discount down). A none voucher deducts zero. Floor the amount at zero.',
              'if eligible:',
              'if False:'),
        '4': ('A voucher is ineligible if subtotal is below 700 cents, except that a premium member may use it '
              'regardless of subtotal.',
              'eligible = subtotal >= 700 or (premium and member)',
              'eligible = subtotal >= 700'),
        '5': ('Shipping is 300 cents in north and 450 in south, waived if the amount after discounts is at least 1200 '
              'cents or the order is store channel.',
              'if amount >= 1200 or not web:',
              'if not web:'),
        '6': ('Add 180 cents for fragile goods, even when shipping is waived, except store orders have no fragile fee.',
              "fragile_fee = 180 if r['fragile'] and web else 0",
              'fragile_fee = 0'),
        '7': ('Tax applies to the discounted amount plus shipping and fragile fee. North tax is 5%, south tax is 9%; '
              'round to nearest cent, with halves rounded up.',
              '(cents*tax_rate+50)//100',
              '0'),
        '8': ('For return orders, negate the discounted amount and its tax component only. Shipping, fragile fee and '
              'their tax remain positive. Compute the tax component to negate by separately rounding tax on the '
              'discounted amount using rule 7. Equivalently, subtract twice the discounted amount plus twice its '
              'separately rounded tax from the otherwise computed total.',
              "if r['return']:",
              'if False:'),
        '9': ('For member web non-return orders only, cap the final total at the original subtotal plus 100 cents.',
              "if member and web and not r['return']:",
              'if False:')}}

RULE_VARIANTS.update({'b1': {'1': ('Normalize worker ids by stripping whitespace and lowercasing; use the normalized ids everywhere.',
              "worker['id'] = worker['id'].strip().lower()",
              "worker['id'] = worker['id']"),
        '2': ('Keep the greatest revision per shift id before any filtering.',
              "shift['revision'] > latest[ident]['revision']",
              "shift['revision'] < latest[ident]['revision']"),
        '3': ('Drop cancelled shifts unless the shift is marked emergency.',
              "if shift['cancelled'] and not shift['emergency']:",
              "if shift['cancelled']:"),
        '4': ('Drop shifts longer than 180 minutes unless marked emergency.',
              "if shift['end'] - shift['start'] > 180 and not shift['emergency']:",
              "if shift['end'] - shift['start'] > 180:"),
        '5': ('Process shifts by day, start minute, emergency first, priority descending, then numeric shift id '
              'ascending.',
              "not s['emergency'],\n                           -s['priority'],s['id']",
              "s['id'],s['priority'],not s['emergency']"),
        '6': ('A worker must have the shift skill in primary; for emergencies, a skill in cross is sufficient as well, '
              'except trainees cannot use cross.',
              "and not (urgent and skill in w['cross'] and not w['trainee'])",
              ''),
        '7': ('A worker may serve their home site or travel if travel is true; emergency senior workers may also serve '
              'away sites without travel permission.',
              "and not (urgent and w['senior']):",
              ':'),
        '8': ('A day in blackout is always unavailable. A day in unavailable also excludes the worker, except an '
              'emergency shift may use a senior worker on an unavailable day.',
              "(day in w['unavailable'] and not (urgent and w['senior']))",
              "(day in w['unavailable'])"),
        '9': ('A worker cannot have overlapping assignments on the same day. Intervals are half-open.',
              'if any(a < end and start < b for a,b,_ in previous):',
              'if False:'),
        '10': ("For any previous assignment that ended no later than this shift's start on the same day, require at "
               'least 30 minutes of gap when the sites differ. Same-site shifts need no gap. An emergency senior '
               'worker is exempt from the different-site gap rule.',
               "if not (urgent and w['senior']) and any(",
               'if False and any('),
        '11': ('Daily committed minutes plus duration cannot exceed daily_limit; for emergencies add 60 minutes to the '
               'limit except for part_time workers.',
               "if urgent and not w['part_time']:",
               'if False:'),
        '12': ('Weekly committed minutes (week = day // 7, including this shift) cannot exceed weekly_limit. Emergency '
               'shifts may exceed that limit by at most 45 minutes, but only for senior workers.',
               'if weekly[ident,week] + duration > weekly_limit:',
               'if False:'),
        '13': ('Among currently eligible and not yet chosen workers, choose home-site before away-site, then lower '
               'already committed weekly minutes, then senior first for emergency shifts only, then normalized worker '
               'id ascending.',
               "(w['home'] != site, weekly[w['id'],week],\n"
               "                                  urgent and not w['senior'], w['id'])",
               "(w['id'],)"),
        '14': ('Trainees are eligible only when a non-trainee senior worker has already been chosen for the same '
               'shift. Recheck eligibility after every choice.',
               "if not w['trainee'] or mentor",
               'if True'),
        '15': ('Commit the chosen assignments only if the full demand is met, except an emergency may commit a partial '
               'assignment. Otherwise discard the chosen list in full.',
               "if len(selected) < shift['demand'] and not urgent:",
               'if False:'),
        '16': ('Update both daily and weekly committed minutes and the assignment history only for committed workers, '
               'before processing the next shift. Emit one row [shift id, list of committed worker ids in selection '
               'order, demand minus number of committed workers] for every processed shift, even when nobody is '
               'assigned.',
               'daily[ident,day] += duration',
               'daily[ident,day] += 0')},
 'b2': {'1': ("Canonicalize each movement sku by replacing it with the alias map's value if present, leaving other "
              'skus unchanged.',
              "r['sku'] = aliases.get(r['sku'],r['sku'])",
              "r['sku'] = 'a' if r['sku'] in aliases else r['sku']"),
        '2': ('Strip surrounding whitespace and lowercase warehouse and destination names in movements.',
              "r['warehouse'] = r['warehouse'].strip().lower()",
              "r['warehouse'] = r['warehouse'] if r['warehouse'] in ('east','west','south') else 'east'"),
        '3': ('Keep the highest numeric revision for each id before filtering.',
              "r['revision'] > latest[ident]['revision']",
              "r['revision'] < latest[ident]['revision']"),
        '4': ('Drop void movements except urgent corrections.',
              "not r['void'] or (r['urgent'] and r['kind']=='correction')",
              "not r['void']"),
        '5': ('Sort remaining movements by day, then kind in order receipt, sale, return, transfer, correction; then '
              'urgent first and numeric id ascending.',
              "order[r['kind']],not r['urgent'],r['id']",
              "r['id'],order[r['kind']],not r['urgent']"),
        '6': ('Receipts add stock up to available capacity. Damaged receipts first reduce requested quantity to '
              'floor(quantity / 2), except urgent receipts accept undamaged and damaged units without that reduction.',
              "wanted = requested//2 if r['damaged'] and not urgent else requested",
              'wanted = requested'),
        '7': ('Sales can use only stock above reserve, except premium customers may use reserve down to zero. The '
              'minimum available amount is zero.',
              'available = max(0,quantity if premium else quantity-reserve)',
              'available = quantity'),
        '8': ('Each customer may buy at most eight units per sku per day across warehouses. The limit is twelve for a '
              'sale marked premium. Only accepted sales consume the quota.',
              'allowance = max(0,limit-quota[key])',
              'allowance = requested'),
        '9': ('Sales use the minimum of requested quantity, stock available and remaining quota; reject the whole sale '
              'if this is less than requested, except urgent or premium sales may accept partial quantities.',
              'if amount < requested and not (urgent or premium):',
              'if False:'),
        '10': ('For every processed sale, retain its canonical sku, warehouse, customer, day, premium flag and '
               'accepted quantity under the sale id (even when accepted quantity is zero).',
               'sales[ident] = (sku,wh,cust,day,premium,amount)',
               'sales[ident] = (sku,wh,cust,day,premium,0)'),
        '11': ('A return refers to a processed sale and must match its canonical sku, warehouse and customer. Returns '
               'for non-matching or absent sales have zero accepted quantity.',
               'if (sku,wh,cust) == (original_sku,original_wh,original_cust):',
               'if (sku,wh) == (original_sku,original_wh):'),
        '12': ('Returns are eligible only when day is from the original sale day through seven days after it, '
               "inclusive, extended to fourteen days for premium sales. Use the original sale's premium flag, not the "
               "return's.",
               'window = 14 if original_premium else 7',
               'window = 100'),
        '13': ('Total accepted returns against a sale cannot exceed its accepted sale quantity. Damaged returns '
               'consume return allowance but do not add stock; undamaged returns are additionally capped by available '
               'warehouse capacity before consuming allowance.',
               'allowance = max(0,sold-returned[ref])',
               'allowance = requested'),
        '14': ('Transfers use stock above reserve at the source and free capacity at destination, capped by requested '
               'quantity. Urgent transfers may use reserve down to zero, but destination capacity is still mandatory. '
               'Transfers to the same warehouse are always rejected.',
               'available = max(0,quantity if urgent else quantity-reserve)',
               'available = quantity'),
        '15': ('Transfers are all-or-nothing unless urgent; committed transfers subtract the accepted quantity at '
               'source and add it at destination. Corrections clamp signed quantity so stock stays between zero and '
               'capacity, except urgent positive corrections may exceed capacity by up to two units. If stock already '
               'exceeds that limit, positive corrections accept zero.',
               'upper = capacity + (2 if urgent else 0)',
               'upper = capacity'),
        '16': ('Update stock immediately for each accepted movement. Emit one [id, accepted amount] row per processed '
               'movement. Include final stock quantities for all warehouse and sku pairs, sorted by warehouse then '
               'sku.',
               "item['quantity'] -= amount\n        sales[ident]",
               "item['quantity'] -= 0\n        sales[ident]")},
 'b3': {'1': ('Normalize both name and parent by stripping surrounding whitespace and lowercasing.',
              "r['name'] = r['name'].strip().lower()",
              "r['name'] = r['name']"),
        '2': ('Keep the greatest numeric revision for each normalized name before filtering.',
              "r['revision'] > latest[name]['revision']",
              "r['revision'] < latest[name]['revision']"),
        '3': ('Exclude disabled selected profiles. An absent or disabled parent is treated as no parent, irrespective '
              "of that parent's ancestors.",
              "if r['enabled']",
              'if True'),
        '4': ("Inherit a copy of an enabled parent's final effective settings and locks; profiles without such a "
              'parent start from defaults and an empty lock set.',
              'if parent in active:',
              'if False:'),
        '5': ('Canonicalize settings keys using aliases. If both a canonical key and its alias occur in the same '
              'settings object, the canonical entry wins, including null. If multiple aliases map to one key and no '
              'canonical key occurs, the lexicographically largest alias wins.',
              'if key in defaults:\n            overrides[key] = value',
              'if key in defaults and key not in overrides:\n            overrides[key] = value'),
        '6': ('Apply the resulting overrides to inherited settings. Null resets a key to its value in defaults; it '
              "does not restore the parent's value.",
              'cfg[key] = defaults[key] if value is None else value',
              'cfg[key] = cfg[key] if value is None else value'),
        '7': ('An inherited locked setting cannot be overridden except by a profile with both owner and emergency '
              'true; even such profiles may never override an inherited lock on mode. Apply this check before the null '
              'reset.',
              "if key in locks and not (special and key != 'mode'):",
              'if key in locks:'),
        '8': ("After processing overrides, add the profile's locks to inherited locks. Locks constrain explicit "
              'overrides in descendants, not the automatic adjustments below.',
              "locks.update(r['locks'])",
              "locks = set(r['locks'])"),
        '9': ('Clamp workers to an integer from 1 through 8 in batch mode, or 1 through 4 in stream mode; an emergency '
              'owner may use up to 6 in stream mode.',
              'workers_max = 8 if batch else (6 if special else 4)',
              'workers_max = 8'),
        '10': ('Clamp retries to 0 through 5 in batch mode or 0 through 2 in stream mode; if audit is true, require at '
               'least one retry.',
               "retry_min = 1 if cfg['audit'] else 0",
               'retry_min = 0'),
        '11': ('Clamp timeout to 10 through 120. Raise it to at least five times the adjusted workers. For remote '
               'storage raise it further to at least 40.',
               "cfg['timeout'] = max(cfg['timeout'],40)",
               "cfg['timeout'] = cfg['timeout']"),
        '12': ('Disable cache when storage is remote, except an emergency owner in batch mode may retain the inherited '
               'or overridden cache flag. Also disable cache whenever audit is true and format is binary, regardless '
               'of that exception.',
               'if (remote and not (special and batch)) or (audit and binary):',
               'if remote:'),
        '13': ('If adjusted cache is false, set cache_mb to zero. Otherwise clamp cache_mb to 8 through 16 times '
               'adjusted workers.',
               "cfg['cache_mb'] = min(16*workers,max(8,cfg['cache_mb']))",
               "cfg['cache_mb'] = max(8,cfg['cache_mb'])"),
        '14': ('Clamp batch_size to 1 through 200 in batch mode or exactly 1 in stream mode. In batch mode with more '
               'than four adjusted workers, require at least 20.',
               "cfg['batch_size'] = min(200,max(20 if workers>4 else 1,cfg['batch_size']))",
               "cfg['batch_size'] = min(200,max(1,cfg['batch_size']))"),
        '15': ('Compression is disabled for binary format except when storage is remote and audit is false. Checksum '
               'is forced true if compression is enabled or audit is true.',
               "if cfg['compress'] or audit:",
               'if False:'),
        '16': ('Trace is forced true when audit is true unless mode is stream and storage is remote. It is forced '
               "false in the latter audit case and otherwise retains its flag. Produce each enabled profile's final "
               'adjusted settings and the sorted list of its accumulated locks.',
               "cfg['trace'] = batch or not remote",
               "cfg['trace'] = True")}})


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def read_json(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv, **kwargs):
    result = subprocess.run(argv, cwd=REPO, text=True, capture_output=True, **kwargs)
    if result.returncode:
        raise RuntimeError(f'{argv[0]} {argv[1]} exited {result.returncode}: {result.stdout}\n{result.stderr}')
    return result.stdout.strip()


def rules(probe):
    task = ROOT / 'tasks' / probe
    instruction = (task / 'instruction.md').read_text()
    matches = re.findall(r'^(\d+)\. (.+)$', instruction, re.M)
    entries = dict(matches)
    specs = RULE_VARIANTS[probe]
    if set(entries) != set(specs) or len(entries) != len(matches) or len(entries) != PROBES[probe][1]:
        raise ValueError(f'{probe}: numbered rule set mismatch')
    solution = (task / 'solution/solve.sh').read_text()
    for number, (phrase, old, new) in specs.items():
        if phrase != entries[number] or solution.count(old) != 1:
            raise ValueError(f'{probe}: rule {number} binding mismatch')
        yield number, solution.replace(old, new, 1)


def check_cli(task, expected):
    with tempfile.TemporaryDirectory(prefix='difficulty-rules-check-', dir=TMP) as temporary:
        report = Path(temporary) / 'check.json'
        command = ['honestenv', 'check', str(task), '--out', str(report)]
        result = subprocess.run(command, cwd=REPO, text=True, capture_output=True,
                                timeout=600)
        print(result.stdout, flush=True)
        if not report.exists():
            raise RuntimeError(result.stderr + result.stdout)
        gates = {g['name']: g for g in read_json(report)['gates']}
        for key in ('schema', 'lint', 'factory', 'nop'):
            if not gates[key]['passed']:
                raise RuntimeError(f'{task.name}: {key}: {gates[key]["details"]}')
        expected_detail = f'Reward {expected}; expected 1.0'
        if gates['oracle']['details'] != expected_detail or result.returncode != int(expected != 1.0):
            raise RuntimeError(f'{task.name}: unexpected oracle: {gates["oracle"]}')
        return {key: gates[key]['passed'] for key in ('schema', 'lint', 'factory')}


def docker_case(tag, task, solution):
    cid = 'difficulty-rules-' + uuid.uuid4().hex
    try:
        run(['docker','run','-d','--name',cid,'--network','none',tag,'sleep','300'],timeout=60)
        start = time.monotonic()
        run(['docker','exec','-i','-u','agent','-w','/app',cid,'sh'],input=solution,timeout=60)
        solve_s = time.monotonic() - start
        run(['docker','cp',str(task/'tests'),cid+':/tests'],timeout=60)
        run(['docker','exec',cid,'sh','/tests/test.sh'],timeout=60)
        reward=float(run(['docker','exec',cid,'cat','/logs/verifier/reward.txt'],timeout=60))
        return reward, solve_s
    finally:
        run(['docker','rm','-f',cid],timeout=60)


def gate_probe(probe):
    task = ROOT/'tasks'/probe
    edits = dict(rules(probe))
    if not os.environ.get('DOCKER_HOST'):
        raise ValueError('DOCKER_HOST is required')
    result = check_cli(task, 1.0)
    with tempfile.TemporaryDirectory(prefix='difficulty-rules-naive-', dir=TMP) as temporary:
        clone = Path(temporary)/('naive-'+probe)
        shutil.copytree(task, clone)
        shutil.copyfile(ROOT/'naive'/f'{probe}.sh', clone/'solution/solve.sh')
        check_cli(clone, 0.0)
    tag = 'difficulty-ladder-rules-'+probe
    try:
        run(['docker','build','-t',tag,str(task/'environment')],timeout=600)
        reward, seconds = docker_case(tag,task,(task/'solution/solve.sh').read_text())
        if reward != 1.0 or seconds >= 60:
            raise ValueError(f'{probe}: reference reward {reward}, seconds {seconds}')
        variants = {}
        for number, solution in edits.items():
            variants[number], _ = docker_case(tag,task,solution)
            if variants[number] != 0.0:
                raise ValueError(f'{probe}: rule {number} reward {variants[number]}')
            print(f'{probe} rule {number}: {variants[number]}',flush=True)
    finally:
        run(['docker','image','rm','-f',tag],timeout=60)
    return {**result, 'oracle': 1.0, 'nop': 0.0, 'naive': 0.0,
            'reference_seconds': seconds, 'rule_variants': variants,
            'task_digest': digest_json(task_digest(task)),
            'naive_sha256': digest(ROOT/'naive'/f'{probe}.sh')}


def gate_run(probes, record):
    path = ROOT/'gates.json'
    gates = read_json(path) if path.exists() else {}
    for probe in probes:
        current = gate_probe(probe)
        if record:
            gates[probe] = current
            write_json(path,gates)
        else:
            previous = gates[probe]
            if {k:v for k,v in current.items() if k!='reference_seconds'} != {
                    k:v for k,v in previous.items() if k!='reference_seconds'}:
                raise ValueError(f'{probe}: gate evidence differs')
            if not 0 <= previous['reference_seconds'] < 60:
                raise ValueError(f'{probe}: invalid recorded runtime')
        print(f'{probe}: gates passed, oracle {current["reference_seconds"]:.3f}s',flush=True)


def model_ready(model):
    deadline = time.monotonic()+900
    while True:
        try:
            payload = json.loads(run(['curl','-sS','--noproxy','*','-m','5',BASE_URL+'/models'],timeout=10))
            if any(item.get('id') == model and item.get('loaded') is True for item in payload['data']):
                return
        except (RuntimeError, KeyError, ValueError, subprocess.TimeoutExpired):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError('model was not loaded within 15 minutes')
        time.sleep(min(60, max(0, deadline-time.monotonic())))


def archive(probe, model):
    destination = ROOT/'records'/probe
    changed = []
    for number in range(1,4):
        name=f'trial-{number}.json'
        source=RAW/probe/name
        if not source.exists():
            continue
        raw=source.read_bytes()
        item=json.loads(raw)
        if item['status']!='complete':
            continue
        if item['config']['model']!=model:
            raise ValueError(f'{probe}/{name}: unexpected model')
        old = ('"model": '+json.dumps(model)).encode()
        new = ('"model": '+json.dumps(MODEL)).encode()
        if raw.count(old)!=1:
            raise ValueError(f'{probe}/{name}: unexpected model representation')
        sanitized=raw.replace(old,new,1)
        item['config']['model']=MODEL
        if json.loads(sanitized)!=item:
            raise ValueError(f'{probe}/{name}: archive normalization differs')
        destination.mkdir(parents=True,exist_ok=True)
        path=destination/name
        if path.exists():
            if path.read_bytes()!=sanitized:
                raise ValueError(f'{probe}/{name}: refusing to overwrite existing record')
        else:
            with tempfile.TemporaryDirectory(prefix='.archive-',dir=destination) as temporary:
                staged=Path(temporary)/name
                staged.write_bytes(sanitized)
                staged.rename(path)
            changed.append(name)
    if changed:
        update_results()
        print(f'{probe}: archived {", ".join(changed)}',flush=True)


def measure(probe, model):
    existing=summarize_probe(probe)
    if existing and 'solve_rate' in existing:
        print(f'{probe}: already archived',flush=True)
        return
    gates=read_json(ROOT/'gates.json')
    if gates[probe]['task_digest'] != digest_json(task_digest(ROOT/'tasks'/probe)):
        raise ValueError(f'{probe}: task differs from gates')
    RAW.mkdir(parents=True,exist_ok=True)
    ERRORS.mkdir(parents=True,exist_ok=True)
    with (TMP/'difficulty-ladder-trial.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        model_ready(model)
        env={**os.environ,'NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost'}
        cmd=['honestenv','trial',str((ROOT/'tasks'/probe).relative_to(REPO)),
             '--base-url',BASE_URL,'--model',model,'--out',str(RAW/probe),'--trials','3']
        with (ERRORS/f'{probe}.log').open('ab') as log:
            process=subprocess.Popen(cmd,cwd=REPO,env=env,stdout=log,stderr=subprocess.STDOUT)
            while True:
                try:
                    rc=process.wait(timeout=60)
                    archive(probe,model)
                    break
                except subprocess.TimeoutExpired:
                    archive(probe,model)
                    print(f'{probe}: trial running',flush=True)
            if rc:
                raise RuntimeError(f'{probe}: trial command failed ({rc}); see error log')
        result=summarize_probe(probe)
        if not result or 'solve_rate' not in result:
            raise ValueError(f'{probe}: trial command ended without three complete records')


def failure_modes(record):
    evidence=[]
    for i,item in enumerate(record,1):
        turns=item['turns']
        parts=[]
        truncated=[str(t['turn']) for t in turns if t['finish_reason']=='length']
        if truncated:
            parts.append('512-token truncation at '+','.join(truncated))
        empty=[str(t['turn']) for t in turns if not t['command'] and t['finish_reason']!='length' and not (item['finish']=='done' and t['turn']==len(turns))]
        if empty:
            parts.append('empty command at '+','.join(empty))
        timeouts=[str(t['turn']) for t in turns if t['timed_out']]
        if timeouts:
            parts.append('command timeout at '+','.join(timeouts))
        nonzero=[str(t['turn']) for t in turns if t['rc'] not in (None,0)]
        if nonzero:
            parts.append('nonzero command exit at '+','.join(nonzero))
        reads=[str(t['turn']) for t in turns if re.search(r'\b(?:cat|head|tail|ls|wc)\b',t['command']) and '>' not in t['command']]
        if reads:
            parts.append('file inspection at '+','.join(reads))
        writes=[str(t['turn']) for t in turns if '>>' in t['command'] or re.search(r'cat\s*>',t['command'])]
        if writes:
            parts.append('file writes at '+','.join(writes))
        command_counts=Counter(t['command'] for t in turns if t['command'])
        repeated=[t['command'] for t in turns if command_counts[t['command']]>1]
        for command in dict.fromkeys(repeated):
            indices=[str(t['turn']) for t in turns if t['command']==command]
            parts.append('identical command at '+','.join(indices))
        if item['reward']==1.0 and item['finish']=='done' and not (truncated or empty or timeouts or nonzero or repeated or len(writes)>1):
            continue
        parts.append(f'{item["finish"]} at {len(turns)}; reward {item["reward"]}')
        evidence.append(f'T{i}: '+', '.join(parts))
    return '; '.join(evidence) or 'None observed'


def summarize_probe(probe):
    directory=ROOT/'records'/probe
    if not directory.exists():
        return None
    names={p.name for p in directory.iterdir()}
    expected={f'trial-{i}.json' for i in range(1,len(names)+1)}
    if not 1<=len(names)<=3 or names != expected:
        raise ValueError(f'{probe}: record set mismatch')
    paths=sorted(directory.iterdir())
    records=[read_json(p) for p in paths]
    config=records[0]['config']
    defaults={'model':MODEL,'base_url':BASE_URL,'trials':3,'max_turns':30,'max_tokens':512,
              'temperature':0.0,'seed':0,'command_timeout':60,'output_chars':4000,
              'task_digest':digest_json(task_digest(ROOT/'tasks'/probe)),
              'prompt_version':'react-v1','agent_user':'agent','pack_version':None,'docker_host':'docker.sock',
              'task':str((ROOT/'tasks'/probe).relative_to(REPO))}
    if config != defaults:
        raise ValueError(f'{probe}: configuration differs from protocol')
    if any(r['status']!='complete' or r['config']!=config or r['reward'] not in (0.0,1.0)
           or r['verify_rc']!=0 or r['finish'] not in ('done','max-turns')
           or not 1<=len(r['turns'])<=30 for r in records):
        raise ValueError(f'{probe}: incomplete or inconsistent records')
    digests={p.name:digest(p) for p in paths}
    if len(records)<3:
        return {'partial_record_count':len(records),'record_sha256':digests}
    solved=sum(r['reward']==1.0 for r in records)
    return {'solve_rate':f'{solved}/3','admitted':solved<=2,
            'median_turns':statistics.median(len(r['turns']) for r in records),
            'finish':dict(sorted(Counter(r['finish'] for r in records).items())),
            'median_wall_seconds':statistics.median(r['wall_s'] for r in records),
            'failure_evidence':failure_modes(records),
            'record_sha256':digests}


def summarize():
    result={}
    for probe,(title,count) in PROBES.items():
        task=ROOT/'tasks'/probe
        measured=summarize_probe(probe) or {}
        complete='solve_rate' in measured
        lines=len((task/'solution/solve.sh').read_text().splitlines()) if task.exists() else None
        result[probe]={'rung':probe[0].upper(),'task':title,'rules':count,'reference_lines':lines,
                       'status':'complete' if complete else 'untested',**measured,
                       **({} if complete else {'untested_reason':UNTESTED_REASONS.get(probe,'No complete trial archive')})}
    return result


def table(summary):
    result=['| Rung | Probe | Task | Rules | Reference lines | Solve rate | Admitted | Median turns | Finish | Median wall seconds | Failure evidence |',
            '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for probe,row in summary.items():
        cells=[row['rung'],probe,row['task'],str(row['rules']),str(row['reference_lines'] or '—')]
        if row['status']=='complete':
            cells.extend([row['solve_rate'],'yes' if row['admitted'] else 'no',str(row['median_turns']),
                          ', '.join(f'{k}: {v}' for k,v in row['finish'].items()),
                          f'{row["median_wall_seconds"]:.3f}',row['failure_evidence']])
        else:
            reason=row['untested_reason']
            if row.get('partial_record_count'):
                reason+=f' {row["partial_record_count"]}/3 complete records; no solve rate.'
            cells.extend(['untested','—','—','—','—',reason])
        result.append('| '+' | '.join(cells)+' |')
    return '\n'.join(result)


def update_results():
    summary=summarize()
    write_json(ROOT/'summary.json',summary)
    path=ROOT/'RESULTS.md'
    if path.exists():
        previous=path.read_text()
        suffix=previous.split('\n## Conclusion\n',1)[1]
    else:
        suffix='\nMeasurements in progress.\n\n## Next levers\n\nCompare rule count and interaction depth after both rungs complete.\n'
    path.write_text('# Interacting rules: difficulty ladder\n\n'+table(summary)+'\n\n## Conclusion\n'+suffix)


def verify(partial=False):
    if {p.name for p in (ROOT/'tasks').iterdir()} != set(PROBES):
        raise ValueError('tasks: probe set mismatch')
    records={p.name for p in (ROOT/'records').iterdir()}
    if not records <= set(PROBES) or (not partial and records != set(PROBES)):
        raise ValueError('records: probe set mismatch')
    gates=read_json(ROOT/'gates.json')
    if set(gates)!=set(PROBES):
        raise ValueError('gate probe set mismatch')
    for probe,entry in gates.items():
        if entry['task_digest']!=digest_json(task_digest(ROOT/'tasks'/probe)):
            raise ValueError(f'{probe}: gate digest differs')
        if entry['naive_sha256']!=digest(ROOT/'naive'/f'{probe}.sh'):
            raise ValueError(f'{probe}: baseline digest differs')
        if set(entry['rule_variants'])!=set(RULE_VARIANTS[probe]) or set(entry['rule_variants'].values())!={0.0}:
            raise ValueError(f'{probe}: rule gate coverage differs')
    actual=summarize()
    if read_json(ROOT/'summary.json')!=actual:
        raise ValueError('summary does not match records')
    rendered='\n'.join(line for line in (ROOT/'RESULTS.md').read_text().splitlines() if line.startswith('|'))
    if rendered!=table(actual):
        raise ValueError('results table does not match summary')
    design_rows = {}
    for line in (ROOT/'DESIGN.md').read_text().splitlines():
        if re.match(r'^\| [AB] \| [ab][1-3] \|',line):
            rung,probe,domain,count,edges=[item.strip() for item in line.strip('|').split('|')]
            if probe in design_rows:
                raise ValueError(f'{probe}: repeated design row')
            design_rows[probe]=(rung,int(count),edges.split(', '))
    if set(design_rows)!=set(PROBES):
        raise ValueError('design probe set mismatch')
    for probe,row in actual.items():
        if row['status']!='complete' and (not partial or probe not in UNTESTED_REASONS):
            raise ValueError(f'{probe}: untested without an allowed partial-study reason')
        list(rules(probe))
        rung,count,edges=design_rows[probe]
        if rung!=row['rung'] or count!=row['rules']:
            raise ValueError(f'{probe}: design rule count differs')
        if len(edges)!=len(set(edges)) or len(edges)<(4 if rung=='A' else 8):
            raise ValueError(f'{probe}: interaction count is too low')
        for edge in edges:
            left,right=[int(x) for x in edge.split('→')]
            if not (1<=left<=count and 1<=right<=count and left!=right):
                raise ValueError(f'{probe}: invalid interaction edge {edge}')
        lower,upper=(40,80) if rung=='A' else (80,140)
        if not lower<=row['reference_lines']<=upper:
            raise ValueError(f'{probe}: reference line count differs from rung')
        task=ROOT/'tasks'/probe
        files={p.relative_to(task).as_posix() for p in task.rglob('*') if p.is_file()}
        expected_files={'instruction.md','task.toml','environment/Dockerfile','environment/generate.py',
                        'solution/solve.sh','tests/test.sh','tests/verify.py'}
        if files!=expected_files or sum((task/p).stat().st_size for p in files)>200_000:
            raise ValueError(f'{probe}: task file set or size differs')
    measured=sum(row['status']=='complete' for row in actual.values())
    if {probe for probe,row in actual.items() if row.get('record_sha256')}!=records:
        raise ValueError('summary and record directory sets differ')
    record_count=sum(len(row.get('record_sha256',{})) for row in actual.values())
    print(f'Verified {len(actual)} task packages, {record_count} complete records, {len(actual)-measured} untested probes')


def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--verify-only',action='store_true')
    mode.add_argument('--verify-partial',action='store_true')
    mode.add_argument('--gates',action='store_true')
    mode.add_argument('--record-gates',action='store_true')
    mode.add_argument('--update-results',action='store_true')
    parser.add_argument('--model')
    selection=parser.add_mutually_exclusive_group()
    selection.add_argument('--rung',choices=('a','b'))
    selection.add_argument('--probe',choices=tuple(PROBES))
    args=parser.parse_args()
    probes=[p for p in PROBES if (not args.rung or p.startswith(args.rung)) and (not args.probe or p==args.probe)]
    if args.verify_only or args.verify_partial:
        verify(partial=args.verify_partial)
    elif args.gates or args.record_gates:
        gate_run(probes,args.record_gates)
    elif args.update_results:
        update_results()
    elif args.model:
        for probe in probes:
            measure(probe,args.model)
    else:
        parser.error('--model is required for trials')


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.TimeoutExpired) as exc:
        print(f'error: {exc}',file=sys.stderr)
        sys.exit(1)
