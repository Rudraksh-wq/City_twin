"""D4, D6, D10: OpenCity files. The site rejects scripts, so these are manual downloads."""

from _common import force_flag, manual, should_skip
from citycare.data.paths import raw_path

BASE = "https://data.opencity.in/dataset"
FILES = {
    "flood_vulnerable": ("flooding-locations-in-bengaluru-urban", "vulnerable locations KML"),
    "flood_prone": ("flooding-locations-in-bengaluru-urban", "flood-prone locations KML"),
    "low_lying": ("flooding-locations-in-bengaluru-urban", "low-lying areas KML"),
    "ward_public_goods": ("bbmp-ward-wise-public-goods-data", "ward-wise public goods CSV"),
    "opencity_hospitals": ("groups/bengaluru-hospitals", "Bengaluru hospitals CSV"),
}

if __name__ == "__main__":
    force = force_flag(__doc__)
    for key, (page, what) in FILES.items():
        if not should_skip(raw_path(key), force):
            manual(raw_path(key), f"{BASE}/{page}", what)
