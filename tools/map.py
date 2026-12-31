"""Crop public-domain Natural Earth admin 0 vectors to the dashboard's four markets."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from shapely.geometry import box, shape

ROOT = Path(__file__).resolve().parents[1]
URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/ca96624a56bd078437bca8184e78163e5039ad19/geojson/ne_50m_admin_0_countries.geojson"
SHA = "3e458fc036ad0a66411f2c1e6cac49c5d7bfb81cb1123bc513b22511a2b7fdeb"
IDENT = {"IRL": "IE", "DEU": "DE", "NLD": "NL", "FRA": "FR"}


def main():
    source = ROOT / "data/raw/countries.json"
    source.parent.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        with urlopen(URL, timeout=60) as r:
            source.write_bytes(r.read())
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected Natural Earth data")
    geo = json.loads(source.read_text(encoding="utf8"))
    extent = box(-13.5, 42.9, 17.5, 56.5)
    paths = []
    for f in geo["features"]:
        code = f["properties"]["ADM0_A3"]
        country = shape(f["geometry"]).intersection(extent).simplify(0.037)
        if country.is_empty:
            continue
        items = list(country.geoms) if hasattr(country, "geoms") else [country]
        path = ""
        for poly in items:
            if poly.area < 0.012:
                continue
            for boundary in [poly.exterior, *poly.interiors]:
                path += (
                    "M"
                    + " ".join(
                        f"{(x + 13) * 640 / 30:.1f},{(56 - y) * 30:.1f}"
                        for x, y in boundary.coords
                    )
                    + "Z"
                )
        if path:
            paths.append([IDENT.get(code, ""), path])
    assert {h for h, _ in paths if h} == set(IDENT.values())
    (ROOT / "docs/land.js").write_text(
        "window.LAND=" + json.dumps(paths, separators=(",", ":")) + ";\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
