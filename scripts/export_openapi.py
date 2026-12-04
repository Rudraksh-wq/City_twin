"""Write the OpenAPI document the frontend types are generated from."""

import json

from citycare.api.app import app
from citycare.config import ROOT

TARGET = ROOT / "frontend" / "src" / "contract" / "openapi.json"


def document() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(document(), encoding="utf-8", newline="\n")
    print(f"wrote {TARGET.relative_to(ROOT)}")
