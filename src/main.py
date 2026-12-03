from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse
import httpx
from apify import Actor

ASHBY_API_BASE = "https://api.ashbyhq.com/posting-api/job-board"


def clean_str(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def to_float_opt(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "").replace("$", "")
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def to_int(value: Any, default: int = 0) -> int:
    num = to_float_opt(value)
    return int(round(num)) if num is not None else default


def extract_board_slug(raw: str) -> str:
    text = clean_str(raw)
    if not text:
        return ""
    if "://" in text or "ashbyhq.com" in text.lower():
        if not text.startswith(("http://", "https://")):
            text = "https://" + text
        parsed = urlparse(text)
        parts = [p for p in parsed.path.split("/") if p]
        if "job-board" in parts:
            idx = parts.index("job-board")
            if idx + 1 < len(parts):
                return parts[idx + 1].strip()
        if parts:
            return parts[0].strip()
        return ""
    return text.strip("/")


def parse_iso_datetime(value: str) -> datetime | None:
    text = clean_str(value)
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def normalize_date_ymd(value: Any) -> str:
    text = clean_str(value)
    if len(text) >= 10 and re.match(r"^\d{4}-\d{2}-\d{2}", text):
        return text[:10]
    return text


def annualize_amount(amount: float | None, interval: str) -> float | None:
    if amount is None or amount <= 0:
        return None
    iv = clean_str(interval).upper()
    if "YEAR" in iv or iv == "ANNUAL":
        return round(amount, 2)
    if "MONTH" in iv:
        return round(amount * 12.0, 2)
    if "WEEK" in iv:
        return round(amount * 52.0, 2)
    if "HOUR" in iv:
        return round(amount * 2080.0, 2)
    return round(amount, 2)


def extract_compensation(comp: Any) -> dict[str, Any]:
    empty = {
        "hasDisclosedSalary": False,
        "compensationSummary": "",
        "salaryMin": None,
        "salaryMax": None,
        "salaryCurrency": "",
        "salaryInterval": "",
        "annualizedSalaryMin": None,
        "annualizedSalaryMax": None,
        "hasEquityComponent": False,
        "hasCommissionComponent": False,
        "compensationTierCount": 0,
    }
    if not isinstance(comp, dict):
        return empty

    summary = clean_str(
        comp.get("compensationTierSummary")
        or comp.get("scrapeableCompensationSalarySummary")
    )
    tiers = comp.get("compensationTiers")
    tier_count = len(tiers) if isinstance(tiers, list) else 0

    components: list[dict[str, Any]] = []
    raw_summary_comps = comp.get("summaryComponents")
    if isinstance(raw_summary_comps, list):
        components.extend([c for c in raw_summary_comps if isinstance(c, dict)])
    if not components and isinstance(tiers, list):
        for t in tiers:
            if isinstance(t, dict) and isinstance(t.get("components"), list):
                components.extend([c for c in t["components"] if isinstance(c, dict)])

    salary_min: float | None = None
    salary_max: float | None = None
    currency = ""
    interval = ""
    has_equity = False
    has_commission = False

    for c in components:
        ctype = clean_str(c.get("compensationType")).lower()
        if "equity" in ctype:
            has_equity = True
        if "commission" in ctype or "bonus" in ctype:
            has_commission = True
        if ctype == "salary":
            c_min = to_float_opt(c.get("minValue"))
            c_max = to_float_opt(c.get("maxValue"))
            c_cur = clean_str(c.get("currencyCode")).upper()
            c_int = clean_str(c.get("interval")).upper()
            if (c_min is not None and c_min > 0) or (c_max is not None and c_max > 0):
                if salary_min is None or (c_min is not None and c_min > 0 and c_min < salary_min):
                    salary_min = c_min if (c_min is not None and c_min > 0) else salary_min
                if salary_max is None or (c_max is not None and c_max > salary_max):
                    salary_max = c_max
                if not currency and c_cur:
                    currency = c_cur
                if not interval and c_int:
                    interval = c_int

    has_salary = bool(
        (salary_min is not None and salary_min > 0)
        or (salary_max is not None and salary_max > 0)
        or bool(summary)
    )

    return {
        "hasDisclosedSalary": has_salary,
        "compensationSummary": summary,
        "salaryMin": round(salary_min, 2) if salary_min is not None else None,
        "salaryMax": round(salary_max, 2) if salary_max is not None else None,
        "salaryCurrency": currency,
        "salaryInterval": interval,
        "annualizedSalaryMin": annualize_amount(salary_min, interval),
        "annualizedSalaryMax": annualize_amount(salary_max, interval),
        "hasEquityComponent": has_equity,
        "hasCommissionComponent": has_commission,
        "compensationTierCount": tier_count,
    }


def transform_job(job: dict[str, Any], board_slug: str, board_total_jobs: int) -> dict[str, Any]:
    job_id = clean_str(job.get("id"))
    title = clean_str(job.get("title"))
    department = clean_str(job.get("department"))
    team = clean_str(job.get("team"))
    location = clean_str(job.get("location"))

    secondary_locs: list[str] = []
    raw_sec = job.get("secondaryLocations")
    if isinstance(raw_sec, list):
        for s in raw_sec:
            if isinstance(s, dict):
                loc_str = clean_str(s.get("location"))
                if loc_str and loc_str not in secondary_locs and loc_str != location:
                    secondary_locs.append(loc_str)

    all_locations = [loc for loc in [location, *secondary_locs] if loc]

    addr_obj = job.get("address") if isinstance(job.get("address"), dict) else {}
    postal = addr_obj.get("postalAddress") if isinstance(addr_obj.get("postalAddress"), dict) else {}
    city = clean_str(postal.get("addressLocality"))
    region = clean_str(postal.get("addressRegion"))
    country = clean_str(postal.get("addressCountry"))

    workplace_type = clean_str(job.get("workplaceType"))
    is_remote_flag = bool(job.get("isRemote", False))
    if not workplace_type:
        if is_remote_flag and "hybrid" in location.lower():
            workplace_type = "Hybrid"
        elif is_remote_flag or "remote" in location.lower():
            workplace_type = "Remote"
        else:
            workplace_type = "OnSite"

    is_fully_remote = workplace_type.lower() == "remote"
    employment_type = clean_str(job.get("employmentType"))
    published_at = clean_str(job.get("publishedAt"))
    is_listed = bool(job.get("isListed", True))

    desc_plain = clean_str(job.get("descriptionPlain"))
    desc_preview = desc_plain[:220] + ("..." if len(desc_plain) > 220 else "")

    comp_info = extract_compensation(job.get("compensation"))

    job_url = clean_str(job.get("jobUrl"))
    apply_url = clean_str(job.get("applyUrl"))
    if not job_url and job_id:
        job_url = f"https://jobs.ashbyhq.com/{board_slug}/{job_id}"

    return {
        "jobId": job_id,
        "companyBoard": board_slug,
        "companyTotalOpenRoles": board_total_jobs,
        "title": title,
        "department": department,
        "team": team,
        "location": location,
        "secondaryLocations": secondary_locs[:15],
        "allLocations": all_locations[:16],
        "city": city,
        "region": region,
        "country": country,
        "workplaceType": workplace_type,
        "isRemoteOrHybrid": is_remote_flag,
        "isFullyRemote": is_fully_remote,
        "employmentType": employment_type,
        "isListed": is_listed,
        "publishedAt": published_at,
        "publishedDate": normalize_date_ymd(published_at),
        **comp_info,
        "descriptionPreview": desc_preview,
        "descriptionPlain": desc_plain[:4000],
        "jobUrl": job_url,
        "applyUrl": apply_url,
        "boardUrl": f"https://jobs.ashbyhq.com/{board_slug}",
    }


async def fetch_company_board(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    board_slug: str,
) -> tuple[str, list[dict[str, Any]]]:
    url = f"{ASHBY_API_BASE}/{board_slug}"
    params = {"includeCompensation": "true"}
    async with semaphore:
        for attempt in range(1, 4):
            try:
                resp = await client.get(url, params=params)
                if resp.status_code == 404:
                    Actor.log.warning(f"Ashby board not found (404): {board_slug}")
                    return board_slug, []
                if resp.status_code in {429, 500, 502, 503, 504}:
                    await asyncio.sleep(1.5 * attempt)
                    continue
                resp.raise_for_status()
                payload = resp.json()
                jobs = payload.get("jobs") if isinstance(payload, dict) else []
                if isinstance(jobs, list):
                    return board_slug, [j for j in jobs if isinstance(j, dict)]
                return board_slug, []
            except Exception as exc:
                if attempt == 3:
                    Actor.log.warning(f"Failed to fetch Ashby board '{board_slug}': {exc}")
                    return board_slug, []
                await asyncio.sleep(1.0 * attempt)
    return board_slug, []


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}

        raw_boards = actor_input.get("companyBoards")
        boards: list[str] = []
        seen_boards: set[str] = set()
        if isinstance(raw_boards, list):
            for entry in raw_boards:
                slug = extract_board_slug(str(entry))
                if slug and slug.lower() not in seen_boards:
                    seen_boards.add(slug.lower())
                    boards.append(slug)
        if not boards:
            boards = ["ramp", "notion", "linear"]

        keyword = clean_str(actor_input.get("keyword")).lower()
        department_filter = clean_str(actor_input.get("department")).lower()
        location_filter = clean_str(actor_input.get("location")).lower()
        workplace_filter = clean_str(actor_input.get("workplaceType")) or "all"
        employment_filter = clean_str(actor_input.get("employmentType")) or "all"
        posted_within_days = max(0, min(to_int(actor_input.get("postedWithinDays"), 0), 365))
        only_with_salary = bool(actor_input.get("onlyWithSalary", False))
        min_salary = max(0.0, to_float_opt(actor_input.get("minSalary")) or 0.0)
        include_unlisted = bool(actor_input.get("includeUnlisted", False))

        sort_by = clean_str(actor_input.get("sortBy")).lower() or "published_desc"
        if sort_by not in {"published_desc", "salary_desc", "company_asc"}:
            sort_by = "published_desc"

        max_items = max(1, min(to_int(actor_input.get("maxItems"), 100), 5000))

        cutoff_dt: datetime | None = None
        if posted_within_days > 0:
            cutoff_dt = datetime.now(timezone.utc) - timedelta(days=posted_within_days)

        headers = {
            "User-Agent": "Ashby-Jobs-Board-Intelligence-Extractor/1.0",
            "Accept": "application/json",
        }
        semaphore = asyncio.Semaphore(5)

        all_records: list[dict[str, Any]] = []
        seen_keys: set[str] = set()

        async with httpx.AsyncClient(timeout=35.0, follow_redirects=True, headers=headers) as client:
            results = await asyncio.gather(
                *(fetch_company_board(client, semaphore, slug) for slug in boards)
            )

        for slug, raw_jobs in results:
            listed_total = sum(1 for j in raw_jobs if j.get("isListed", True))
            for job in raw_jobs:
                if not include_unlisted and job.get("isListed") is False:
                    continue
                rec = transform_job(job, slug, listed_total)
                dedup_key = f"{slug.lower()}:{rec['jobId'] or rec['jobUrl'] or rec['title']}"
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                all_records.append(rec)

        filtered: list[dict[str, Any]] = []
        for rec in all_records:
            if workplace_filter.lower() != "all":
                if rec["workplaceType"].lower() != workplace_filter.lower():
                    continue
            if employment_filter.lower() != "all":
                if rec["employmentType"].lower() != employment_filter.lower():
                    continue
            if only_with_salary and not rec["hasDisclosedSalary"]:
                continue
            if min_salary > 0:
                sal_check = rec["annualizedSalaryMax"] or rec["annualizedSalaryMin"] or rec["salaryMax"] or rec["salaryMin"] or 0.0
                if sal_check < min_salary:
                    continue
            if cutoff_dt is not None:
                pub_dt = parse_iso_datetime(rec["publishedAt"])
                if pub_dt is None or pub_dt < cutoff_dt:
                    continue
            if department_filter:
                dept_blob = f"{rec['department']} {rec['team']}".lower()
                if department_filter not in dept_blob:
                    continue
            if location_filter:
                loc_blob = " ".join([
                    rec["location"],
                    *rec["secondaryLocations"],
                    rec["city"],
                    rec["region"],
                    rec["country"],
                ]).lower()
                if location_filter not in loc_blob:
                    continue
            if keyword:
                blob = " ".join([
                    rec["companyBoard"],
                    rec["title"],
                    rec["department"],
                    rec["team"],
                    rec["location"],
                    rec["descriptionPlain"],
                ]).lower()
                if keyword not in blob:
                    continue
            filtered.append(rec)

        if sort_by == "salary_desc":
            filtered.sort(
                key=lambda r: (
                    r.get("annualizedSalaryMax") or r.get("salaryMax") or 0.0,
                    r.get("publishedAt") or "",
                ),
                reverse=True,
            )
        elif sort_by == "company_asc":
            filtered.sort(key=lambda r: (r.get("companyBoard", "").lower(), r.get("title", "").lower()))
        else:
            filtered.sort(key=lambda r: (r.get("publishedAt") or "", r.get("companyBoard") or ""), reverse=True)

        final_records = filtered[:max_items]

        chunk_size = 200
        for i in range(0, len(final_records), chunk_size):
            await Actor.push_data(final_records[i : i + chunk_size])

        Actor.log.info(
            f"Extraction complete: boards={len(boards)}, discovered={len(all_records)}, matched={len(filtered)}, exported={len(final_records)} Ashby jobs."
        )
