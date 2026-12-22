"""Compare the tracked dashboard to the pure generator, without creating runtime files."""
import argparse
import json
from pathlib import Path

from configure import dashboard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="Refresh only the public dashboard definition")
    args = parser.parse_args()
    path = Path(__file__).parent / "grafana/dashboards/libraflow-dashboard.json"
    current = dashboard()
    elements = current["spec"]["elements"]
    if len(elements) != 15 or current["metadata"]["name"] != "libraflow-mh05":
        raise SystemExit("Unexpected panel count or dashboard ID")
    for key, title in (("panel-19", "DEV application logs"), ("panel-20", "PROD application logs")):
        if elements[key]["spec"]["title"] != title:
            raise SystemExit("Missing log panel: " + title)
    if args.export:
        path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8", newline="\n")
    if json.loads(path.read_text(encoding="utf-8")) != current:
        raise SystemExit("Stale dashboard export. Review configure.py then run with --export.")
    print("Dashboard export matches all 15 generated panels.")


if __name__ == "__main__":
    main()
