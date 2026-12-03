"""Read-only discovery from the NAC catalogue and versioned official evidence."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

from bs4 import BeautifulSoup

from check_cycles import extract_cycles
from matching import SINGAPORE_TIME


DIRECTORY = "https://www.nac.gov.sg/find-your-funding/projects/"
BASELINE = Path(__file__).with_name("data") / "source_baseline.json"
HOSTS = {"www.nac.gov.sg", "nac.gov.sg", "isomer-user-content.by.gov.sg"}


def allowed(url):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname in HOSTS and p.port in (None, 443) and not p.username


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise ValueError("Non-official redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    if not allowed(url):
        raise ValueError("Only allowlisted official pages can be read")
    request = Request(url, headers={"User-Agent": "ArtLaunch/0.2 official-source-check"})
    with build_opener(OfficialRedirect()).open(request, timeout=20) as response:
        data = response.read(8_000_001)
    if len(data) > 8_000_000:
        raise ValueError("Official document too large")
    return data


def directory_links(html):
    soup = BeautifulSoup(html, "html.parser")
    links = {}
    for a in (soup.find("main") or soup).find_all("a", href=True):
        url = urljoin(DIRECTORY, a["href"]).split("#")[0].split("?")[0]
        name = a.get_text(" ", strip=True)
        if url.startswith(DIRECTORY) and url != DIRECTORY and name and len(name) < 350:
            links[url] = name
    return [{"name": name, "url": url} for url, name in sorted(links.items())]


def page_evidence(grant, html, pdf=None):
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main") or soup
    for tag in main.find_all(["script", "style", "nav", "footer", "svg"]):
        tag.decompose()
    headings = main.find_all(["h2", "h3"])
    section = next((h for h in headings if "eligibility criteria" in h.get_text(" ", strip=True).lower()), None)
    eligibility = section.find_next("ul") if section else None
    materials_heading = next((s for s in main.find_all("summary") if "prepare your supporting materials" in s.get_text(" ", strip=True).lower()), None)
    materials = materials_heading.find_parent("details").find("ol") if materials_heading else None
    if eligibility is None or materials is None or not soup.h1:
        raise ValueError("Official page structure changed")
    evidence = {"name": soup.h1.get_text(" ", strip=True), "source": grant["source_url"],
                "eligibility": [li.get_text(" ", strip=True) for li in eligibility.find_all("li", recursive=False)],
                "materials": [li.get_text(" ", strip=True) for li in materials.find_all("li", recursive=False)],
                "cycles": extract_cycles(html),
                "guideline_links": sorted({urljoin(grant["source_url"], a["href"]) for a in main.find_all("a", href=True)
                                           if ".pdf" in a["href"].lower() and "guideline" in a.get_text(" ", strip=True).lower()}),
                "page_text": main.get_text(" ", strip=True)[:50000]}
    if pdf is not None:
        evidence["guideline_sha256"] = hashlib.sha256(pdf).hexdigest()
        from io import BytesIO
        from pypdf import PdfReader
        evidence["guide_text"] = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf)).pages)[:70000]
    digest = {k: v for k, v in evidence.items() if k not in {"page_text", "guide_text"}}
    evidence["fingerprint"] = hashlib.sha256(json.dumps(digest, sort_keys=True).encode()).hexdigest()
    evidence["retrieved"] = datetime.now(SINGAPORE_TIME).isoformat()
    return evidence


def load_baseline():
    return json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {}


def collect_one(grant, baseline, fetcher=fetch):
    old = baseline.get(grant["grant_id"], {})
    try:
        evidence = page_evidence(grant, fetcher(grant["source_url"]), fetcher(grant["guidelines_url"]))
        changes = []
        if evidence["cycles"] != grant["cycles"]:
            changes.append("官网轮次与已整理规则不同")
        if old.get("fingerprint") != evidence["fingerprint"]:
            changes.append("官网条件、材料或指南版本有变化，需要人工复核")
        status = "needs_review" if changes else "current"
        return dict(grant_id=grant["grant_id"], status=status, issues=changes, evidence=evidence)
    except Exception:
        # Never use a failed fetch as evidence that the rules remain current.
        return dict(grant_id=grant["grant_id"], status="unverified",
                    issues=["本次未能核对官网，暂按已保存资料展示；需核实后再确认推荐。"], evidence=old)


def collect(catalog, fetcher=fetch):
    baseline = load_baseline()
    with ThreadPoolExecutor(max_workers=2) as pool:
        records = list(pool.map(lambda g: collect_one(g, baseline, fetcher), catalog))
    try:
        discovered = directory_links(fetcher(DIRECTORY))
        directory_status = "current"
    except Exception:
        discovered, directory_status = [], "unavailable"
    covered = {g["source_url"] for g in catalog}
    return {"records": {r["grant_id"]: r for r in records},
            "discovered": [dict(d, supported=d["url"] in covered) for d in discovered],
            "directory_status": directory_status,
            "retrieved": datetime.now(SINGAPORE_TIME).isoformat()}


if __name__ == "__main__":
    # Explicit maintenance operation; application sessions never replace baselines.
    from workflow import grants
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture-baseline", action="store_true")
    args = parser.parse_args()
    if args.capture_baseline:
        records = {}
        for grant in grants():
            item = page_evidence(grant, fetch(grant["source_url"]), fetch(grant["guidelines_url"]))
            if item["cycles"] != grant["cycles"]:
                raise SystemExit("Review changed rounds before capturing baseline")
            records[grant["grant_id"]] = item
        BASELINE.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Saved source comparison baseline; this is not a complete eligibility audit.")
    else:
        result = collect(grants())
        print(json.dumps({k: v["status"] for k, v in result["records"].items()}))
        print("Discovered:", len(result["discovered"]))
