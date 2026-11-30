"""Fill each college's financial aid office and net price calculator URLs from IPEDS.

Reads the federal IPEDS directory file (HD, for example HD2024.csv from
https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx) and matches it to
``colleges.unitid``. A college without a UNITID, or whose HD row has no URL, keeps
what it has: blank never clears a stored URL. Dry run by default; ``--apply`` writes.

The HD file is untrusted input: run with ``python -I`` and pass its path.

    uv run --env-file .env.local python -I scripts/colleges/import_college_aid_urls.py --hd HD2024.csv [--apply]
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

# -I drops cwd and the script dir from sys.path; locate the repo from this file, never cwd.
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import select

from src.colleges.aid_urls import normalize_aid_url
from src.colleges.models import College
from src.db.base import get_session_factory

FIELDS = {"financial_aid_url": "FAIDURL", "net_price_calculator_url": "NPRICURL"}


def read_hd(path: Path) -> dict[int, dict[str, str | None]]:
    """UNITID -> cleaned URLs. Rows with a bad UNITID are skipped."""
    csv.field_size_limit(10_000_000)
    out: dict[int, dict[str, str | None]] = {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = {"UNITID", *FIELDS.values()} - set(reader.fieldnames or ())
        if missing:
            sys.exit(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        for rec in reader:
            unitid = (rec.get("UNITID") or "").strip()
            if re.fullmatch(r"\d{6}", unitid):
                out[int(unitid)] = {field: normalize_aid_url(rec.get(col)) for field, col in FIELDS.items()}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hd", type=Path, required=True, help="IPEDS HD csv (e.g. HD2024.csv)")
    parser.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    args = parser.parse_args()

    hd = read_hd(args.hd)
    counts = dict.fromkeys(("with_unitid", "not_in_hd", "changed", *FIELDS), 0)
    with get_session_factory()() as db:
        colleges = db.scalars(select(College).where(College.unitid.is_not(None))).all()
        counts["with_unitid"] = len(colleges)
        not_found = []
        for college in colleges:
            urls = hd.get(college.unitid)
            if urls is None:
                counts["not_in_hd"] += 1
                not_found.append(f"{college.unitid} {college.name} ({college.state})")
                continue
            changed = False
            for field, url in urls.items():
                if url:
                    counts[field] += 1
                    if getattr(college, field) != url:
                        setattr(college, field, url)
                        changed = True
            counts["changed"] += changed
        if args.apply:
            db.commit()
        else:
            db.rollback()

    print(f"HD rows: {len(hd)}; colleges with a UNITID: {counts['with_unitid']}; not in HD: {counts['not_in_hd']}")
    print(f"with financial aid URL: {counts['financial_aid_url']}; with net price calculator URL: "
          f"{counts['net_price_calculator_url']}; colleges changed: {counts['changed']}")
    for line in not_found:
        print(f"  not in HD: {line}")
    print("Applied." if args.apply else "Dry run: nothing written. Re-run with --apply to save.")


if __name__ == "__main__":
    main()
