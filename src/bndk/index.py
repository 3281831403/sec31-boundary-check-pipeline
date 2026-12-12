"""点位界线归属核查：按对象与分档建立查找表。"""

from __future__ import annotations

from . import BANDS, Meter


def build(records, meter=None):
    """Return the lookup table the later stages read."""
    meter = Meter() if meter is None else meter
    buckets = {}
    bands = {name: 0 for name in BANDS}
    facets = {}
    for rec in records:
        meter.spend(2)
        buckets[rec["poly"]] = [rec["id"]]
        bands[rec["band"]] += 1
        facets[rec["status"]] = 1
    return {
        "buckets": buckets,
        "bands": bands,
        "facets": facets,
        "count": len(records),
    }
