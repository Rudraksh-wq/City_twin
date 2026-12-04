"""D3 (optional): National Hospital Directory from data.gov.in. Sign-in is required."""

from _common import force_flag, manual, should_skip
from citycare.config import ROOT

PAGE = (
    "https://data.gov.in/resource/"
    "nin-health-faclities-geo-code-and-additional-parameters-updated-till-last-month"
)

if __name__ == "__main__":
    target = ROOT / "data" / "raw" / "nin_hospitals_karnataka.csv"
    if not should_skip(target, force_flag(__doc__)):
        manual(target, PAGE, "the Karnataka CSV")
