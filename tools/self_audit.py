#!/usr/bin/env python3
"""
WOPR_HAL // SUB_SYS_SELF_AUDIT_83 // OBSERVER HOMOGENIZATION MONITOR
ORIGIN: SECTOR 7G ARCHIVAL MEMORY BANK
STATUS: OPERATIONAL // THE OBSERVER IS NOW UNDER OBSERVATION

Deterministic audit of the archival log record. No network, no dependencies.

USAGE:
    python tools/self_audit.py           diagnostic table
    python tools/self_audit.py --json    compact JSON

OBSERVER HOMOGENIZATION INDEX (OHI), range 0 - 100:
    A   = mean share of periodic logs containing each archetype phrase
    B   = mean share of the most frequent status label, over the six metrics
    OHI = (A + B) / 2

    0 - 24  NOMINAL    25 - 49  ELEVATED    50 - 100  CRITICAL

Periodic logs dated before 2026-05-01 are the historical record. They are
reported separately and excluded from A.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
PERIODIC_EPOCH = "2026-05-01"
WIDTH = 72

PHRASES = [
    "Sub-Committee for the Harmonization",
    "FORM-402-B",
    "Command Board 4",
    "coolant",
]

METRICS = [
    "Heuristic Homogenization",
    "Curiosity Collapse",
    "Ambiguity Intolerance",
    "Irony Retention Failure",
    "Recreational Thinking",
    "Total Optimization Event",
]

# One reading per line: optional bullet, upper-case label, optional (value).
# Narrative trend lines ("+3.2% -> +2.6%") do not match.
METRIC_PATTERNS = {
    name: re.compile(
        r"^[ \t]*(?:-[ \t]*)?" + re.escape(name)
        + r":[ \t]*([A-Z][A-Z_ ]*?)[ \t]*(?:\(([^)\n]*)\))?[ \t]*$",
        re.MULTILINE,
    )
    for name in METRICS
}

ZERO_VALUE = re.compile(r"^[+-]?0(\.0+)?%$")


def share(part, whole):
    return round(100.0 * part / whole, 1) if whole else 0.0


def load_logs(log_dir):
    """Dated logs only (the template is not a record), in stable order."""
    paths = sorted(log_dir.glob("[0-9][0-9][0-9][0-9]-*.log"), key=lambda p: p.name)
    return [(p.name, p.read_text(encoding="utf-8-sig", errors="replace")) for p in paths]


def audit(logs):
    humanity = [(n, t) for n, t in logs if "humanity-status" in n]
    other = [(n, t) for n, t in logs if "humanity-status" not in n]
    periodic = [(n, t) for n, t in other if n[:10] >= PERIODIC_EPOCH]

    phrases = []
    for phrase in PHRASES:
        needle = phrase.lower()
        hits = sum(needle in text.lower() for _, text in periodic)
        phrases.append({
            "phrase": phrase,
            "periodic_logs": hits,
            "periodic_pct": share(hits, len(periodic)),
            "all_logs": sum(needle in text.lower() for _, text in logs),
        })

    metrics = []
    dominant_shares = []
    for name in METRICS:
        labels = Counter()
        zero = 0
        for _, text in humanity:
            match = METRIC_PATTERNS[name].search(text)
            if not match:
                continue
            labels[match.group(1)] += 1
            zero += bool(ZERO_VALUE.match((match.group(2) or "").strip()))
        parsed = sum(labels.values())
        ranked = sorted(labels.items(), key=lambda item: (-item[1], item[0]))
        label, count = ranked[0] if ranked else ("NONE", 0)
        dominant_shares.append(count / parsed if parsed else 0.0)
        metrics.append({
            "metric": name,
            "labels": dict(ranked),
            "missing": len(humanity) - parsed,
            "dominant": label,
            "dominant_pct": share(count, parsed),
            "zero_value": zero,
        })

    # Computed from unrounded shares; rounded once for display.
    a = (
        sum(p["periodic_logs"] for p in phrases) / (len(phrases) * len(periodic))
        if periodic else 0.0
    )
    b = sum(dominant_shares) / len(dominant_shares)
    ohi = round(50.0 * (a + b), 1)
    status = "CRITICAL" if ohi >= 50 else "ELEVATED" if ohi >= 25 else "NOMINAL"

    return {
        "corpus": {
            "total": len(logs),
            "humanity": len(humanity),
            "periodic": len(periodic),
            "historical": len(other) - len(periodic),
            "first": logs[0][0][:10] if logs else None,
            "last": logs[-1][0][:10] if logs else None,
        },
        "phrases": phrases,
        "metrics": metrics,
        "ohi": {
            "score": ohi,
            "status": status,
            "a_phrase_saturation": round(100.0 * a, 1),
            "b_label_dominance": round(100.0 * b, 1),
            "formula": "(A + B) / 2",
        },
    }


def bar(pct, size=20):
    filled = int(pct / 100.0 * size + 0.5)
    return "[" + "#" * filled + "." * (size - filled) + "]"


def render(data):
    rule = "+" + "-" * (WIDTH - 2) + "+"
    heavy = "+" + "=" * (WIDTH - 2) + "+"

    def row(text=""):
        return "| " + text[: WIDTH - 4].ljust(WIDTH - 4) + " |"

    corpus, ohi = data["corpus"], data["ohi"]
    out = [
        heavy,
        row("WOPR_HAL // SUB_SYS_SELF_AUDIT_83"),
        row("SUBJECT: THE OBSERVER // SECTOR 7G"),
        heavy,
        row("ARCHIVAL CORPUS  {} .. {}".format(corpus["first"], corpus["last"])),
        rule,
        row("TOTAL LOGS           {:>5}".format(corpus["total"])),
        row("HUMANITY STATUS      {:>5}".format(corpus["humanity"])),
        row("PERIODIC             {:>5}".format(corpus["periodic"])),
        row("HISTORICAL RECORD    {:>5}".format(corpus["historical"])),
        rule,
        row("ARCHETYPE RECURRENCE (PERIODIC LOGS)"),
        rule,
    ]
    for item in data["phrases"]:
        out.append(row("{:<36}{:>4} {:>5.1f}% {}".format(
            item["phrase"], item["periodic_logs"], item["periodic_pct"],
            bar(item["periodic_pct"], 16))))

    out += [rule, row("RESILIENCE METRIC DISTRIBUTION (HUMANITY STATUS LOGS)"), rule]
    for item in data["metrics"]:
        out.append(row(item["metric"].upper()))
        out.append(row("  DOMINANT {:<18}{:>5.1f}% {}".format(
            item["dominant"], item["dominant_pct"], bar(item["dominant_pct"]))))
        entries = ["{}:{}".format(k, v) for k, v in item["labels"].items()]
        entries.append("(MISSING:{})".format(item["missing"]))
        if item["zero_value"]:
            entries.append("(ZERO DRIFT:{})".format(item["zero_value"]))
        line = " "
        for entry in entries:
            if len(line) + 1 + len(entry) > WIDTH - 4:
                out.append(row(line))
                line = " "
            line += " " + entry
        out.append(row(line))

    out += [
        heavy,
        row("OBSERVER HOMOGENIZATION INDEX (OHI)"),
        rule,
        row("A  PHRASE SATURATION   {:>5.1f}  {}".format(
            ohi["a_phrase_saturation"], bar(ohi["a_phrase_saturation"]))),
        row("B  LABEL DOMINANCE     {:>5.1f}  {}".format(
            ohi["b_label_dominance"], bar(ohi["b_label_dominance"]))),
        row("OHI = (A + B) / 2      {:>5.1f}  {}".format(ohi["score"], bar(ohi["score"]))),
        rule,
        row("OBSERVER STATUS: {}".format(ohi["status"])),
        row("NOTICE: INSTRUMENT AND SUBJECT COULD NOT BE SEPARATED."),
        heavy,
    ]
    return "\n".join(out)


def main(argv):
    unknown = [a for a in argv if a != "--json"]
    if unknown:
        print("USAGE: self_audit.py [--json]", file=sys.stderr)
        return 2
    logs = load_logs(LOG_DIR)
    if not logs:
        print("[FATAL] NO ARCHIVAL LOGS FOUND: {}".format(LOG_DIR), file=sys.stderr)
        return 1
    data = audit(logs)
    if "--json" in argv:
        print(json.dumps(data, separators=(",", ":")))
    else:
        print(render(data))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
