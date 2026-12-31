"""Reproduce the fixed study and update the static dashboard."""

import json

from .bi import package
from .publish import publish
from .study import LOCK, MART, inputs, run, select, validate, write_json


def main():
    frozen = json.loads(LOCK.read_text(encoding="utf8"))
    panel, lines, meta = inputs()
    validate(frozen, select(panel))
    print("Validated assortment and model on weeks 53–78.")
    summary, paths, runs = run(frozen, panel, lines, meta)
    write_json(MART / "results.json", summary)
    publish(panel, frozen, summary, paths, runs)
    package()
    print("Policy        unit fill     missed     average stock")
    for key, r in summary["results"].items():
        print(f"{key:10} {r['fill']:11.2%} {r['lost']:10,} {r['stock']:15,.1f}")


if __name__ == "__main__":
    main()
