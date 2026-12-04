"""D11: hourly rainfall from the Open-Meteo historical API (no key)."""

import sys

from _common import download, force_flag
from citycare.data.paths import load_config
from citycare.data.rainfall import point_file

URL = (
    "https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}"
    "&start_date={start}&end_date={end}&hourly=precipitation&timezone=Asia/Kolkata"
)


def main() -> int:
    force = force_flag(__doc__)
    config = load_config("datasets")
    ok = True
    for event, spec in config["rain_events"].items():
        for name, point in config["rain_points"].items():
            url = URL.format(**point, start=spec["start"], end=spec["end"])
            ok &= download(url, point_file(event, name), force)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
