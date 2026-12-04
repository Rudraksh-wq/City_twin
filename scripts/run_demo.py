"""Start both servers, open the dashboard and let the scripted demo play. Stop with Ctrl+C.

The demo replays 5 Sept 2022. The script and its sample report always use the mock model, so the
run is the same every time and needs no key. A report you type yourself goes to Gemini when
GEMINI_API_KEY is set. Pass --offline to draw the map from the cached roads instead of online
tiles.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

from citycare.config import ROOT

API = "http://127.0.0.1:8000/api/health"
WEB = "http://localhost:5173/"
START_TIMEOUT_S = 120


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            body = response.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return False
    return url != API or json.loads(body).get("status") == "ok"


def stop(process: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, 15)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="use the cached-road basemap")
    parser.add_argument("--no-browser", action="store_true", help="print the address only")
    options = parser.parse_args()

    if reachable(API) or reachable(WEB):
        raise SystemExit("Port 8000 or 5173 is already in use. Stop the running app first.")
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("npm was not found. Install Node.js, then run make setup.")
    # No auto-reload here: the demo should run exactly the code it started with.
    api = [sys.executable, "-m", "uvicorn", "citycare.api.app:app", "--port", "8000"]
    servers = [
        subprocess.Popen(
            command,
            cwd=ROOT,
            start_new_session=os.name != "nt",
        )
        for command in (api, [npm, "run", "dev:web"])
    ]
    try:
        deadline = time.monotonic() + START_TIMEOUT_S
        while not (reachable(API) and reachable(WEB)):
            if any(s.poll() is not None for s in servers) or time.monotonic() > deadline:
                raise SystemExit("The servers did not start. See the output above.")
            time.sleep(0.5)
        address = WEB + "?demo=1" + ("&basemap=offline" if options.offline else "")
        print(f"\nDemo ready at {address}\nPress Ctrl+C to stop.\n")
        if not options.no_browser:
            webbrowser.open(address)
        while all(s.poll() is None for s in servers):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for server in servers:
            if server.poll() is None:
                stop(server)


if __name__ == "__main__":
    main()
