"""点位界线归属核查：校验并回答一个问句。"""

from __future__ import annotations

from . import BAND_AT, BANDS, GROUPS, Meter

KEYS = ("poly", "band", "facet", "floor", "limit")


def check(spec):
    """Return (ok, reason); a refused question touches nothing."""
    if not isinstance(spec, dict) or set(spec) != set(KEYS):
        return False, "shape"
    name = spec["poly"]
    band = spec["band"]
    facet = spec["facet"]
    floor = spec["floor"]
    limit = spec["limit"]
    if not isinstance(name, str) or (name != "*" and name not in GROUPS):
        return False, "group"
    if not isinstance(band, str) or (band != "*" and band not in BANDS):
        return False, "band"
    if not isinstance(facet, str) or not facet or len(facet) > 32:
        return False, "facet"
    if not isinstance(floor, int) or isinstance(floor, bool) or not 0 <= floor <= 128:
        return False, "floor"
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        return False, "limit"
    return True, ""


def _order(row):
    return (-row["worst"], row["poly"])


def run(state, spec, meter):
    """Return the rows one question asks for."""
    keeper = state["keeper"]
    key = spec["poly"]
    kept = keeper.get(key)
    if kept is not None:
        meter.spend(1)
        return list(kept)
    meter.spend(len(state["records"]))
    names = GROUPS if spec["poly"] == "*" else (spec["poly"],)
    cells = {}
    for name in names:
        for record_id in state["index"]["buckets"].get(name, ()):
            rec = state["by_id"][record_id]
            meter.spend(1)
            if spec["band"] != "*" and rec["band"] != spec["band"]:
                continue
            if spec["facet"] != "*" and rec["status"] != spec["facet"]:
                continue
            if rec["weight"] <= spec["floor"]:
                continue
            cell = cells.get((name, rec["band"]))
            if cell is None:
                cells[(name, rec["band"])] = {"poly": name, "band": rec["band"],
                                              "hits": 1, "worst": rec["weight"]}
            else:
                cell["hits"] += 1
                if rec["weight"] > cell["worst"]:
                    cell["worst"] = rec["weight"]
    rows = list(cells.values())
    rows = rows[: spec["limit"]]
    rows.sort(key=_order)
    keeper.put(key, rows)
    return rows
