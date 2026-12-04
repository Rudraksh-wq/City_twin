"""D8: 198-ward boundaries (fallback source; OpenCity rejects scripted downloads)."""

import sys

from _common import download, force_flag
from citycare.data.paths import raw_path

URL = "https://raw.githubusercontent.com/suvajit/opendata/master/BBMP/data/JSON/BBMPwards.geojson"

if __name__ == "__main__":
    sys.exit(0 if download(URL, raw_path("wards_boundaries"), force_flag(__doc__)) else 1)
