"""Bench for sec31-boundary-check-pipeline: every target next to its threshold.

Run from the repo root:  python tools/bench.py
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))

from bndk import BAND_AT, BANDS, GROUPS, pipeline  # noqa: E402

NAME = "sec31-boundary-check-pipeline"
PACKAGE = "bndk"
GROUP = "poly"
FACET = "status"
RECORDS_KEY = "points"
GROUPS_KEY = "polygons"
FACETS_KEY = "statuses"
TOP_KEY = "top_status"
SEED = 9
LARGE_SEED = 19
ASK_SEED = 33
LARGE_ASK_SEED = 53
CORPUS = 260
BAD = 18
ASKS = 24
CAPACITY = 3
LARGE_CORPUS = 2600
LARGE_BAD = 180
LARGE_ASKS = 240
T_INTAKE = 1798
T_ASKS = 357
T_NARROW = 15
T_INTAKE_LARGE = 17976
T_ASKS_LARGE = 30996
T_BYTES = 18372
T_BYTES_LARGE = 186020

SEP = "|"
FIELDS = ('id', 'poly', 'status', 'point', 'lon', 'lat', 'ring', 'dwell')
REASONS = ('shape', 'id', 'poly', 'status', 'point', 'lon', 'lat', 'ring', 'dwell')
CUTS = (64, 36, 15)
STATUSES = ('ok', 'suspect', 'void')
POINT_RE = re.compile(r"^PT-[0-9]{6}$")
LON_RE = re.compile(r"^-?\d{1,3}\.\d{5}$")
LAT_RE = re.compile(r"^-?\d{1,3}\.\d{5}$")


def sample(rng, pos):
    lon = "%.5f" % rng.uniform(-179.9, 179.9)
    lat = "%.5f" % rng.uniform(-89.9, 89.9)
    return {
        "poly": GROUPS[pos % len(GROUPS)],
        "status": rng.choice(STATUSES),
        "point": "PT-%06d" % rng.randrange(1, 999999),
        "lon": lon,
        "lat": lat,
        "ring": str(rng.choice((0, 0, 1, 2, 4, 7, 9, 12))),
        "dwell": str(rng.choice((0, 30, 90, 150, 600, 3600, 86400))),
    }


def mangle(reason, fields):
    if reason == "shape":
        fields = dict(fields)
        del fields["status"]
        return fields
    if reason == "id":
        return dict(fields, id="0")
    if reason == "poly":
        return dict(fields, poly="AU-9999")
    if reason == "status":
        return dict(fields, status="open")
    if reason == "point":
        return dict(fields, point="PT-12")
    if reason == "lon":
        return dict(fields, lon="181.00000")
    if reason == "lat":
        return dict(fields, lat="-90.00001")
    if reason == "ring":
        return dict(fields, ring="13")
    if reason == "dwell":
        return dict(fields, dwell="86401")
    raise KeyError(reason)


def render(fields):
    return SEP.join(str(fields[name]) for name in FIELDS if name in fields)


def make_lines(seed, count, bad_count):
    rng = random.Random(seed)
    lines = []
    good = count - bad_count
    for pos in range(good):
        fields = sample(rng, pos)
        fields["id"] = str(pos + 1)
        lines.append(render(fields))
    for pos in range(bad_count):
        fields = sample(rng, good + pos)
        fields["id"] = str(good + pos + 1)
        reason = REASONS[pos % len(REASONS)]
        lines.append(render(mangle(reason, fields)))
    return lines


def spec_for(name, band, facet, floor, limit):
    return {GROUP: name, "band": band, "facet": facet,
            "floor": floor, "limit": limit}


def specs_for(seed, count):
    rng = random.Random(seed)
    out = []
    for pos in range(count):
        out.append(spec_for(
            GROUPS[pos % len(GROUPS)],
            rng.choice(BANDS + ("*",)),
            rng.choice(('ok', 'suspect', 'void') + ("*",)),
            rng.choice((0, 2, 5, 9, 14, 22)),
            rng.choice((1, 2, 4, 7)),
        ))
    return out


def ref_band(weight):
    if weight >= CUTS[0]:
        return BANDS[0]
    if weight >= CUTS[1]:
        return BANDS[1]
    if weight >= CUTS[2]:
        return BANDS[2]
    return BANDS[3]


def ref_score(rec):
    total = 0
    if int(rec["ring"]) == 0:
        total += 32
    if rec["status"] != "ok":
        total += 25
    if int(rec["dwell"]) < 120:
        total += 19
    if abs(float(rec["lat"])) > 60:
        total += 14
    if float(rec["lon"]) < 0:
        total += 8
    return total


def ref_parse(lines):
    records = []
    refused = {}
    for raw in lines:
        parts = raw.split(SEP)
        reason = ""
        if len(parts) != 8:
            reason = "shape"
        elif not parts[0].isdigit() or not 1 <= int(parts[0]) <= 999999999:
            reason = "id"
        elif parts[1] not in GROUPS:
            reason = "poly"
        elif parts[2] not in STATUSES:
            reason = "status"
        elif not POINT_RE.match(parts[3]):
            reason = "point"
        elif not LON_RE.match(parts[4]) or not -180.0 <= float(parts[4]) <= 180.0:
            reason = "lon"
        elif not LAT_RE.match(parts[5]) or not -90.0 <= float(parts[5]) <= 90.0:
            reason = "lat"
        elif not parts[6].isdigit() or not 0 <= int(parts[6]) <= 12:
            reason = "ring"
        elif not parts[7].isdigit() or not 0 <= int(parts[7]) <= 86400:
            reason = "dwell"
        if reason:
            refused[reason] = refused.get(reason, 0) + 1
            continue
        rec = {"id": int(parts[0])}
        rec["poly"] = parts[1]
        rec["status"] = parts[2]
        rec["point"] = parts[3]
        rec["lon"] = parts[4]
        rec["lat"] = parts[5]
        rec["ring"] = parts[6]
        rec["dwell"] = parts[7]
        rec["weight"] = ref_score(rec)
        rec["band"] = ref_band(rec["weight"])
        records.append(rec)
    return records, refused


def ref_bands(records):
    counts = {name: 0 for name in BANDS}
    for rec in records:
        counts[rec["band"]] += 1
    return counts


def ref_facets(records):
    counts = {}
    for rec in records:
        counts[rec[FACET]] = counts.get(rec[FACET], 0) + 1
    return counts


def ref_top(records):
    counts = ref_facets(records)
    if not counts:
        return ""
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]


def row_key(row):
    return (-row["worst"], -row["hits"], BAND_AT[row["band"]], row["poly"])


def ref_rows(records, spec):
    names = GROUPS if spec[GROUP] == "*" else (spec[GROUP],)
    cells = {}
    for name in names:
        for rec in records:
            if rec[GROUP] != name:
                continue
            if spec["band"] != "*" and rec["band"] != spec["band"]:
                continue
            if spec["facet"] != "*" and rec[FACET] != spec["facet"]:
                continue
            if rec["weight"] < spec["floor"]:
                continue
            cell = cells.get((name, rec["band"]))
            if cell is None:
                cells[(name, rec["band"])] = {GROUP: name, "band": rec["band"],
                                              "hits": 1, "worst": rec["weight"]}
            else:
                cell["hits"] += 1
                if rec["weight"] > cell["worst"]:
                    cell["worst"] = rec["weight"]
    rows = list(cells.values())
    rows.sort(key=row_key)
    return rows[: spec["limit"]]


def mark(value, limit):
    return "ok" if value <= limit else "over"


def share(hit, total):
    return 0.0 if not total else float(hit) / float(total)


def main():
    lines = make_lines(SEED, CORPUS, BAD)
    state = pipeline.open_batch(lines, CAPACITY)
    records, refused = ref_parse(lines)
    intake = state["meter"].units
    specs = specs_for(ASK_SEED, ASKS)
    wrong = 0
    for spec in specs:
        if pipeline.ask(state, spec)["rows"] != ref_rows(records, spec):
            wrong += 1
    ask_units = state["meter"].units - intake
    narrow = pipeline.open_batch(list(lines), CAPACITY)
    floor = narrow["meter"].units
    pipeline.ask(narrow, spec_for(GROUPS[3], "*", "*", 0, 1))
    narrow_units = narrow["meter"].units - floor
    data = pipeline.dump(state)
    summary = pipeline.summary(state)
    seen = []
    for capacity in (0, 1, 3):
        probe = pipeline.open_batch(list(lines), capacity)
        seen.append([pipeline.ask(probe, spec)["rows"] for spec in specs[:4]])
    expected = [ref_rows(records, spec) for spec in specs[:4]]
    stable = seen[0] == seen[1] == seen[2] == expected
    again = pipeline.open_batch(list(lines), CAPACITY)
    plain = pipeline.dump(again)
    for spec in specs[:6]:
        pipeline.ask(again, spec)
    payload = json.loads(data)
    canonical = set(payload) == {"count", "bands", FACETS_KEY, "records"}
    ordered = (list(payload.get("bands", {})) == sorted(payload.get("bands", {}))
               and list(payload.get(FACETS_KEY, {})) == sorted(payload.get(FACETS_KEY, {})))
    settled = pipeline.dump(again) == plain and canonical and ordered
    large_lines = make_lines(LARGE_SEED, LARGE_CORPUS, LARGE_BAD)
    large = pipeline.open_batch(large_lines, CAPACITY)
    large_intake = large["meter"].units
    large_specs = specs_for(LARGE_ASK_SEED, LARGE_ASKS)
    for spec in large_specs:
        pipeline.ask(large, spec)
    large_ask_units = large["meter"].units - large_intake
    large_bytes = len(pipeline.dump(large))
    print("sec31-boundary-check-pipeline bench")
    print("lines=%d bad=%d accepted=%d refused=%d"
          % (len(lines), BAD, len(records), sum(refused.values())))
    print("agreement=%.3f  target=1.000"
          % share(ASKS - wrong, ASKS))
    print("intake=%d  cap=%d  %s" % (intake, T_INTAKE, mark(intake, T_INTAKE)))
    print("asks=%d  cap=%d  %s" % (ask_units, T_ASKS, mark(ask_units, T_ASKS)))
    print("narrow=%d  cap=%d  %s"
          % (narrow_units, T_NARROW, mark(narrow_units, T_NARROW)))
    print("dump=%d  cap=%d  %s" % (len(data), T_BYTES, mark(len(data), T_BYTES)))
    print("consistency=%s" % ("ok" if stable else "bad"))
    print("determinism=%s" % ("ok" if settled else "bad"))
    print("summary_keys=%d/9" % len(summary))
    print("large_intake=%d  cap=%d  %s"
          % (large_intake, T_INTAKE_LARGE, mark(large_intake, T_INTAKE_LARGE)))
    print("large_asks=%d  cap=%d  %s"
          % (large_ask_units, T_ASKS_LARGE, mark(large_ask_units, T_ASKS_LARGE)))
    print("large_dump=%d  cap=%d  %s"
          % (large_bytes, T_BYTES_LARGE, mark(large_bytes, T_BYTES_LARGE)))
    print("dump_keys=%s" % sorted(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
