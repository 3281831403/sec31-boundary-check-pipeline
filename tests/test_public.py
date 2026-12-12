"""Public checks for sec31-boundary-check-pipeline.

The export is generated from a fixed seed, so a red case is reproducible.
These checks pin the contract the counted targets rest on: what a batch
reports about itself, what a bucket holds, how two bands of one object stay
distinct, that the floor is inclusive, and that published counters match the
rows actually handed back."""

from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

NAME = "sec31-boundary-check-pipeline"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bndk import BAND_AT, BANDS, GROUPS, Meter, index, ingest, pipeline  # noqa: E402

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
EXPECTED_KEYS = {
    RECORDS_KEY,
    GROUPS_KEY,
    "refused",
    "asks",
    "rows",
    "bands",
    FACETS_KEY,
    TOP_KEY,
    "cache",
}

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


def rows_of(state, spec):
    answer = pipeline.ask(state, spec)
    assert answer.get("ok") is True, answer
    return answer["rows"]


def test_batch_publishes_its_counters():
    state = pipeline.open_batch(make_lines(SEED, CORPUS, BAD), CAPACITY)
    summary = pipeline.summary(state)
    records, _refused = ref_parse(make_lines(SEED, CORPUS, BAD))
    assert set(summary) == EXPECTED_KEYS
    assert summary[RECORDS_KEY] == CORPUS - BAD
    assert summary["refused"] == BAD
    assert summary["bands"] == ref_bands(records)
    assert sum(summary[FACETS_KEY].values()) == summary[RECORDS_KEY]


def test_bucket_holds_every_id_of_its_object():
    records, _refused = ref_parse(make_lines(SEED, CORPUS, BAD))
    table = index.build(records, Meter())
    for name in GROUPS[:5]:
        wanted = sorted(rec["id"] for rec in records if rec[GROUP] == name)
        assert sorted(table["buckets"].get(name, [])) == wanted
    assert sum(len(bucket) for bucket in table["buckets"].values()) == len(records)


def test_two_bands_of_one_object_are_not_merged():
    state = pipeline.open_batch(make_lines(SEED, CORPUS, BAD), 2)
    records, _refused = ref_parse(make_lines(SEED, CORPUS, BAD))
    name = GROUPS[4]
    first = spec_for(name, BANDS[0], "*", 0, 8)
    second = spec_for(name, BANDS[1], "*", 0, 8)
    assert rows_of(state, first) == ref_rows(records, first)
    assert rows_of(state, second) == ref_rows(records, second)
    assert rows_of(state, first) == ref_rows(records, first)


def test_floor_includes_records_on_the_boundary():
    state = pipeline.open_batch(make_lines(SEED, CORPUS, BAD), CAPACITY)
    records, _refused = ref_parse(make_lines(SEED, CORPUS, BAD))
    for name in GROUPS[:3]:
        floor = min(rec["weight"] for rec in records if rec[GROUP] == name)
        spec = spec_for(name, "*", "*", floor, 40)
        rows = rows_of(state, spec)
        assert rows == ref_rows(records, spec)
        assert sum(row["hits"] for row in rows) == sum(
            1 for rec in records if rec[GROUP] == name)


def test_published_rows_match_the_answers():
    state = pipeline.open_batch(make_lines(SEED, CORPUS, BAD), CAPACITY)
    records, _refused = ref_parse(make_lines(SEED, CORPUS, BAD))
    total = 0
    specs = specs_for(SEED, 5)
    for spec in specs:
        rows = rows_of(state, spec)
        assert rows == ref_rows(records, spec)
        total += len(rows)
    summary = pipeline.summary(state)
    assert summary["asks"] == 5
    assert summary["rows"] == total
    assert json.loads(pipeline.dump(state))["count"] == summary[RECORDS_KEY]
