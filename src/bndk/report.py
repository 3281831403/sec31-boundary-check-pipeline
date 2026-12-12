"""点位界线归属核查：把一批状态汇总成对外文字。"""

from __future__ import annotations


def _top(counts):
    """Most frequent facet value, ties settled by the smaller name."""
    best = ""
    best_count = 1 << 30
    for name in counts:
        if counts[name] < best_count:
            best = name
            best_count = counts[name]
    return best


def build(state):
    """Return the published summary for one batch state."""
    table = state["index"]
    stats = state["stats"]
    return {
        "points": table["count"],
        "polygons": len(table["buckets"]),
        "refused": sum(stats["refused"].values()),
        "asks": stats["asks"],
        "bands": {band: 1 for band in set(rec["band"] for rec in state["records"])},
        "statuses": {name: table["facets"].get(name, 0)
                     for name in set(rec["status"] for rec in state["records"])},
        "top_status": _top({name: table["facets"].get(name, 0)
                          for name in set(rec["status"] for rec in state["records"])}),
        "cache": state["keeper"].stats(),
    }


def render(summary):
    """Render the summary as stable text lines."""
    lines = ["points=%d" % summary["points"],
             "polygons=%d" % summary["polygons"],
             "refused=%d" % summary["refused"],
             "asks=%d" % summary["asks"]]
    for band, count in summary["bands"].items():
        lines.append("band:%s=%d" % (band, count))
    for name, count in summary["statuses"].items():
        lines.append("facet:%s=%d" % (name, count))
    lines.append("top_status=%s" % summary["top_status"])
    cache = summary["cache"]
    lines.append("cache=%d/%d/%d/%d" % (cache["hits"], cache["misses"],
                                              cache["evictions"], cache["held"]))
    return "\n".join(lines)
