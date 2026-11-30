# /// script
# requires-python = ">=3.10"
# dependencies = ["beautifulsoup4>=4.12,<5"]
# ///
import json
import sys
from datetime import datetime
from tempfile import NamedTemporaryFile
from pathlib import Path
from urllib.request import urlopen

from bs4 import BeautifulSoup

from matching import GRANT_FILE, SINGAPORE_TIME


def extract_cycles(html: bytes) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    schedules = []
    for table in soup.find_all("table"):
        rows = [
            [" ".join(cell.stripped_strings) for cell in row.find_all(["th", "td"], recursive=False)]
            for row in table.find_all("tr")
        ]
        for index, row in enumerate(rows):
            headers = [" ".join(text.lower().split()).rstrip(" *") for text in row]
            event_headers = {"for projects taking place on or after", "for projects starting on or after", "project start date must be on or after"}
            event_header = next((h for h in headers if h in event_headers), None)
            if "apply by" not in headers or event_header is None:
                continue
            deadline_col = headers.index("apply by")
            event_col = headers.index(event_header)
            cycles = []
            for cells in rows[index + 1:]:
                raw_deadline = cells[deadline_col]
                fmt = "%d %b %Y by %I:%M %p SGT" if " PM " in raw_deadline or " AM " in raw_deadline else "%d %b %Y by %H:%M SGT"
                deadline = datetime.strptime(raw_deadline, fmt)
                earliest = datetime.strptime(cells[event_col], "%d %b %Y").date()
                cycles.append({
                    "apply_by": deadline.replace(tzinfo=SINGAPORE_TIME).isoformat(),
                    "earliest_event_date": earliest.isoformat(),
                })
            schedules.append(cycles)
            break
    if not schedules or not schedules[0]:
        raise ValueError("No application cycles found on the NAC page.")
    if any(schedule != schedules[0] for schedule in schedules[1:]):
        raise ValueError("The application schedules on the NAC page disagree.")
    return schedules[0]


def main() -> int:
    status = 0
    records = {}
    for path in sorted(GRANT_FILE.parent.glob("nac_*.json")):
        sample = json.loads(path.read_text(encoding="utf-8"))
        with urlopen(sample["source_url"], timeout=30) as response:
            html = response.read()
        cycles = extract_cycles(html)
        page = BeautifulSoup(html, "html.parser")
        section = next(h for h in page.find_all("h2") if "eligibility criteria" in h.get_text(" ", strip=True).lower())
        eligibility = section.find_next("ul")
        heading = next((s for s in page.find_all("summary") if "prepare your supporting materials" in s.get_text(" ", strip=True).lower()), None)
        materials = heading.find_parent("details").find("ol") if heading else None
        if eligibility is None or materials is None:
            raise ValueError(f"Missing eligibility or document list: {path.name}")
        records[sample["grant_id"]] = {
            "source": sample["source_url"], "retrieved": datetime.now(SINGAPORE_TIME).isoformat(),
            "name": page.h1.get_text(" ", strip=True),
            "eligibility": [li.get_text(" ", strip=True) for li in eligibility.find_all("li", recursive=False)],
            "materials": [li.get_text(" ", strip=True) for li in materials.find_all("li", recursive=False)],
            "cycles": cycles,
        }
        print(sample["name"], json.dumps(cycles, indent=2))
        if cycles != sample["cycles"]:
            print("The NAC schedule differs from the local sample.", file=sys.stderr)
            status = 1
        else:
            print(f"All {len(cycles)} cycles match the local sample.")
    if status == 0:
        snapshot = GRANT_FILE.with_name("research_snapshot.json")
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=snapshot.parent, delete=False) as tmp:
            json.dump(records, tmp, ensure_ascii=False, indent=2)
        Path(tmp.name).replace(snapshot)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
