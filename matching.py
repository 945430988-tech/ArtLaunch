import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


GRANT_FILE = Path(__file__).parent / "data" / "nac_pp_general.json"
SINGAPORE_TIME = timezone(timedelta(hours=8))


def find_matching_cycles(submit_at: datetime, first_show_date: date) -> list[dict]:
    """Find NAC P&P cycles matching both dates; naive submission times use SGT."""
    grant = json.loads(GRANT_FILE.read_text(encoding="utf-8"))
    return matching_cycles(grant, submit_at, first_show_date)


def matching_cycles(grant: dict, submit_at: datetime, event_date: date) -> list[dict]:
    if submit_at.tzinfo is None:
        submit_at = submit_at.replace(tzinfo=SINGAPORE_TIME)

    matches = []
    for cycle in grant["cycles"]:
        deadline = datetime.fromisoformat(cycle["apply_by"])
        earliest_show = date.fromisoformat(cycle["earliest_event_date"])
        if submit_at <= deadline and event_date >= earliest_show:
            matches.append(cycle)
    return matches
