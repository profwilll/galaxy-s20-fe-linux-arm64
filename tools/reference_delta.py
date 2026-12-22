#!/usr/bin/env python3
"""Compare reservations from two generations of downstream sources, without loading a device."""
import json
import os
from pathlib import Path
import tempfile

if __package__:
    from . import memory_map as memory
else:
    import memory_map as memory


def diff(lineage, aucb):
    # Apply the existing interval arithmetic with explicit labels for the two sources.
    fixed = memory.compare(lineage, aucb)
    result = {k.replace("mainline", "lineage").replace("downstream", "aucb"): v
              for k, v in fixed.items() if k.endswith("_only")}

    def requests(tree):
        values = {row["node"]: row for row in tree["dynamic"]}
        if len(values) != len(tree["dynamic"]):
            raise ValueError("Duplicate dynamic reservation")
        return values

    newer, older = requests(lineage), requests(aucb)
    result["dynamic"] = {key: {"lineage": newer.get(key), "aucb": older.get(key)}
                         for key in sorted(newer.keys() | older.keys())
                         if newer.get(key) != older.get(key)}
    return result


def main():
    os.umask(0o077)
    output = {"unit": "bytes", "intervals": "[start,end)", "status": "manual review required"}
    for key, folder in (("lineage", "reference"), ("aucb", "aucb")):
        first, second = (memory.read(memory.WORK / folder / f"candidate-{n}.dtb")
                         for n in ("03", "06"))
        if first != second:
            raise ValueError(f"{key} revision comparison changed")
        output[key] = first
    delta = diff(output["lineage"], output["aucb"])
    output["differences"] = delta
    for name in ("lineage_only", "aucb_only"):
        print(name, delta[name])
    print("Changed dynamic requests", sorted(delta["dynamic"]))
    with tempfile.TemporaryDirectory(dir=memory.WORK) as tmp:
        path = Path(tmp) / "report.json"
        path.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
        path.replace(memory.WORK / "downstream-delta.json")
    print("R8Q_DOWNSTREAM_REVIEW_REQUIRED")


if __name__ == "__main__":
    main()
