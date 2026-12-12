"""点位界线归属核查

Stages exchange plain dicts; the shapes below are the frozen contract.

    Record = {"id": int, "poly": str, "status": str, "point": str, "lon": str, "lat": str, "ring": str, "dwell": str, "weight": int, "band": str}
    Row    = {"poly": str, "band": str, "hits": int, "worst": int}
    Spec   = {"poly": str, "band": str, "facet": str, "floor": int, "limit": int}

One line is one point tested against one polygon; the weight sums the
doubt its position earns and the band cuts that weight at three marks.

Rows answer one question by grouping the surviving records by object and band.

Every stage bills abstract work units for what it touches.  A caller may hand
in a :class:`Meter`; without one the stage keeps a throw-away counter, so two
passes over one export bill the same.
"""

from __future__ import annotations

__all__ = ["BANDS", "BAND_AT", "GROUPS", "Meter"]

BANDS = ('outside', 'grazing', 'inside', 'deep')

BAND_AT = {name: position for position, name in enumerate(BANDS)}

GROUPS = (
    "AU-1011",
    "AU-1012",
    "AU-1013",
    "AU-1014",
    "AU-1015",
    "AU-2011",
    "AU-2012",
    "AU-2013",
    "AU-2014",
    "AU-2015",
    "AU-3011",
    "AU-3012",
    "AU-3013",
    "AU-3014",
    "AU-3015",
    "AU-4011",
    "AU-4012",
    "AU-4013",
    "AU-4014",
    "AU-4015",
)


class Meter:
    """Counts abstract work units billed by the stages that touch a line."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def spend(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Meter(units=%d)" % self.units
