"""点位界线归属核查：逐行读入一份导出。

A line that fails any check is refused with one reason code and never reaches
the ledger; the remaining fields are copied as they arrived and the doubt
weight is summed from the attribute rules.
"""

from __future__ import annotations

import re

from . import BANDS, GROUPS, Meter

SEP = "|"
CUTS = (64, 36, 15)
STATUSES = ('ok', 'suspect', 'void')
POINT_RE = re.compile(r"^PT-[0-9]{6}$")
LON_RE = re.compile(r"^-?\d{1,3}\.\d{5}$")
LAT_RE = re.compile(r"^-?\d{1,3}\.\d{5}$")


def _refuse(parts):
    if len(parts) != 8:
        return "shape"
    elif not parts[0].isdigit() or not 1 <= int(parts[0]) <= 999999999:
        return "id"
    elif parts[1] not in GROUPS:
        return "poly"
    elif parts[2] not in STATUSES:
        return "status"
    elif not POINT_RE.match(parts[3]):
        return "point"
    elif not LON_RE.match(parts[4]) or not -180.0 <= float(parts[4]) <= 180.0:
        return "lon"
    elif not LAT_RE.match(parts[5]) or not -90.0 <= float(parts[5]) <= 90.0:
        return "lat"
    elif not parts[7].isdigit() or not 0 <= int(parts[7]) <= 86400:
        return "dwell"
    return ""


def _band(weight):
    top, middle, base = CUTS[0] + 12, CUTS[1] - 6, CUTS[2] + 4
    if weight >= top:
        return BANDS[0]
    if weight >= middle:
        return BANDS[1]
    if weight >= base:
        return BANDS[2]
    return BANDS[3]


SCORING = (
    (32, lambda rec: int(rec["ring"]) == 0),
    (25, lambda rec: rec["status"] != "ok"),
    (19, lambda rec: int(rec["dwell"]) < 120),
    (14, lambda rec: abs(float(rec["lat"])) > 60),
    (8, lambda rec: float(rec["lon"]) < 0),
)


def _score(rec):
    total = 0
    for points, hit in SCORING:
        if hit(rec):
            total += points
    return total


def _shape(parts):
    rec = {"id": int(parts[0])}
    rec["poly"] = parts[1]
    rec["status"] = parts[2]
    rec["point"] = parts[3]
    rec["lon"] = parts[4]
    rec["lat"] = parts[5]
    rec["ring"] = parts[6]
    rec["dwell"] = parts[7]
    return rec


def read(lines, meter=None):
    """Parse one export into records plus a refusal tally."""
    meter = Meter() if meter is None else meter
    records = []
    refused = {}
    for raw in lines:
        meter.spend(len(raw))
        parts = raw.split(SEP)
        why = _refuse(parts)
        if why:
            refused[why] = refused.get(why, 0) + 1
            continue
        rec = _shape(parts)
        rec["weight"] = _score(rec)
        rec["band"] = _band(rec["weight"])
        records.append(rec)
        meter.spend(9)
    return records, refused
