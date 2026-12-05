"""Recompute the paired metrics from released observations using Python 3."""
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))

def paired_sim(rows):
    groups = {v: {} for v in ("v8", "v9")}
    for r in rows:
        key = (r["scene"], r["run"], r["asset"])
        group = groups[r["version"]]
        if key in group:
            raise ValueError(f"Repeated inspection {key}")
        group[key] = r
    if groups["v8"].keys() != groups["v9"].keys():
        raise ValueError("Missing paired inspection")
    for key, row in groups["v8"].items():
        other = groups["v9"][key]
        if any(row[f] != other[f] for f in ("seed","start","yaw","truth","condition","budget")):
            raise ValueError(f"Unmatched test conditions for {key}")
    for ver, by_key in groups.items():
        counts = Counter()
        for row in by_key.values():
            truth, final = row["truth"], row["final"]
            if truth in ("inside","outside"):
                counts["visible"] += 1
                counts["first"] += row["first"] == truth
                counts["correct"] += final == truth
            else:
                counts[truth] += 1
                counts[truth+"_issued"] += final not in ("unreadable","no_report")
        print(f"{ver}  first {counts['first']}/{counts['visible']}, final {counts['correct']}/{counts['visible']}, "
              f"covered reports {counts['hidden_issued']}/{counts['hidden']}, removed reports {counts['removed_issued']}/{counts['removed']}")

def real_photos(rows, label):
    print(label)
    for ver in ("v8","v9"):
        outside = [r for r in rows if r["truth"]=="outside"]
        inside = [r for r in rows if r["truth"]=="inside"]
        count=lambda data,state: sum(r[ver]==state for r in data)
        print(f"{ver}  detected {count(outside,'outside')}/{len(outside)}, outside to normal {count(outside,'inside')}/{len(outside)}, "
              f"normal alarms {count(inside,'outside')}/{len(inside)}, outside held {count(outside,'unreadable')}/{len(outside)}")

if __name__ == "__main__":
    paired_sim(read("episodes.json"))
    real_photos([r for r in read("photos.json") if r["group"]=="prospective"], "Unseen field photos, reference confirmed")
    real_photos(read("archive.json"), "Archived photos (photo-level regression)")
