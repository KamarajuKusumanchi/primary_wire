#!/usr/bin/env python3
"""
update_source.py

Interactively add or update a single company's entry in sources/sources.yaml.

Usage:
    python update_source.py

Requires:
    pip install yfinance ruamel.yaml
"""

import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import yfinance as yf
except ImportError:
    sys.exit("Missing dependency. Install with: pip install yfinance")

from utils.sources_utils import SOURCES_PATH

try:
    from ruamel.yaml import YAML
except ImportError:
    sys.exit("Missing dependency. Install with: pip install ruamel.yaml")

LEGAL_SUFFIXES = [
    "Incorporated", "Inc.", "Inc", "Corporation", "Corp.", "Corp",
    "Company", "Co.", "Co", "Limited", "Ltd.", "Ltd", "plc", "PLC",
    "Holding Company", "Holdings", "Holding", "Group", "L.L.C.", "LLC",
]

# Optional listing-path fields, mapped to their prompt text. A source normally
# needs at most one of them: news_path is for Q4 IR sites, news_releases_path
# for the other platforms (see PLATFORMS in utils/sources_utils.py).
LISTING_PATH_PROMPTS = {
    "news_releases_path": "News releases path (non-Q4 sites)",
    "news_path": "News path (Q4 sites)",
}


def make_slug(name: str) -> str:
    """Derive a short slug from a company's display name."""
    s = re.sub(r"\(.*?\)", "", name)  # drop parentheticals
    for suf in LEGAL_SUFFIXES:
        s = re.sub(rf",?\s*\b{re.escape(suf)}\b\.?\s*$", "", s)
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def fetch_company_name(ticker: str) -> Optional[str]:
    """Best-effort lookup of company name via yfinance. Returns None on failure."""
    try:
        info = yf.Ticker(ticker).info
        return info.get("longName") or info.get("shortName")
    except Exception as e:
        print(f"  Lookup failed ({e}).")
        return None


def prompt(text: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        val = input(f"{text}{suffix}: ").strip()
        if val:
            return val
        if default is not None:
            return default
        print("  This field is required.")


def confirm(text: str, default: Optional[bool] = None) -> bool:
    if default is True:
        suffix = "[Y/n]"
    elif default is False:
        suffix = "[y/N]"
    else:
        suffix = "[y/n]"
    while True:
        val = input(f"{text} {suffix}: ").strip().lower()
        if val == "" and default is not None:
            return default
        if val in ("y", "yes"):
            return True
        if val in ("n", "no"):
            return False
        print("  Please answer y or n.")


def slug_taken(sources, slug: str, exclude_ticker: Optional[str] = None) -> bool:
    for s in sources:
        if s.get("ticker") == exclude_ticker:
            continue
        if s.get("slug") == slug:
            return True
    return False


def prompt_for_slug(sources, suggested: str, exclude_ticker: Optional[str] = None) -> str:
    while True:
        slug = prompt("Slug", default=suggested)
        if slug_taken(sources, slug, exclude_ticker=exclude_ticker):
            print(f"  Slug '{slug}' is already used by another entry. Choose a different one.")
            continue
        return slug


def prompt_optional(text: str, default: str = "") -> Optional[str]:
    """Prompt for an optional field. Enter keeps the current value, typing replaces it, '-' deletes it."""
    suffix = f" [{default}]" if default else ""
    val = input(f"{text}{suffix}: ").strip()
    if val == "-":
        return None
    if val == "":
        return default or None
    return val


def listing_path_order(sources, existing=None) -> list[str]:
    """Return the listing-path fields in the order they should be prompted.

    A field already set on *existing* comes first. Otherwise, fields used by
    more entries in sources.yaml come first.
    """
    counts = dict.fromkeys(LISTING_PATH_PROMPTS, 0)
    for source in sources:
        for field in counts:
            if source.get(field):
                counts[field] += 1

    return sorted(
        LISTING_PATH_PROMPTS,
        key=lambda field: (not (existing and existing.get(field)), -counts[field]),
    )


def prompt_listing_paths(sources, existing=None) -> dict[str, Optional[str]]:
    """Prompt for the listing-path fields, stopping once one of them has a value.

    Returns the resulting value (or None) for every listing-path field,
    including those that were never prompted for.
    """
    values = {
        field: existing.get(field) if existing else None
        for field in LISTING_PATH_PROMPTS
    }
    for field in listing_path_order(sources, existing):
        values[field] = prompt_optional(LISTING_PATH_PROMPTS[field], default=values[field] or "")
        if values[field]:
            break
    return values


def main():
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)

    if not SOURCES_PATH.exists():
        sys.exit(f"sources.yaml not found at {SOURCES_PATH}")
    with open(SOURCES_PATH) as f:
        data = yaml.load(f)
    sources = data["sources"]

    ticker = prompt("Ticker").upper()
    existing = next((s for s in sources if s.get("ticker") == ticker), None)

    print(f"Looking up company name for {ticker}...")
    name = fetch_company_name(ticker)
    if not name:
        name = prompt("Could not auto-fetch name. Enter company name manually")

    print(f"Company name: {name}")

    if existing:
        print(f"Found existing entry for {ticker}.")
        suggested_slug = existing.get("slug", make_slug(name))
        slug = prompt_for_slug(sources, suggested_slug, exclude_ticker=ticker)
    else:
        print(f"No existing entry for {ticker}. Creating a new one.")
        suggested_slug = make_slug(name)
        slug = prompt_for_slug(sources, suggested_slug, exclude_ticker=None)

    if existing:
        ir_url = prompt("IR URL", default=existing.get("ir_url"))
    else:
        ir_url = prompt("IR URL")

    # news_url is optional and only needed when press releases are hosted on
    # a different domain than the IR URL above (e.g. IBM, Lockheed Martin --
    # see sources.yaml's field documentation). Leave blank for the common
    # case where ir_url's host serves both.
    news_url = prompt_optional(
        "News URL (press releases, only if different host than IR URL)",
        default=existing.get("news_url", "") if existing else "",
    )

    listing_paths = prompt_listing_paths(sources, existing)

    if existing:
        original_snapshot = {
            "slug": existing.get("slug"),
            "name": existing.get("name"),
            "ticker": existing.get("ticker"),
            "ir_url": existing.get("ir_url"),
            "news_url": existing.get("news_url"),
            "news_releases_path": existing.get("news_releases_path"),
            "news_path": existing.get("news_path"),
            "notes": existing.get("notes"),
        }
        existing["slug"] = slug
        existing["name"] = name
        existing["ir_url"] = ir_url
        if news_url:
            existing["news_url"] = news_url
        elif "news_url" in existing:
            del existing["news_url"]
        for field, value in listing_paths.items():
            if value:
                existing[field] = value
            elif field in existing:
                del existing[field]
        notes = prompt_optional("Notes", default=existing.get("notes", ""))
        if notes:
            existing["notes"] = notes
        elif "notes" in existing:
            del existing["notes"]
        entry = existing
        action = "Updated"
        new_snapshot = {
            "slug": entry.get("slug"),
            "name": entry.get("name"),
            "ticker": entry.get("ticker"),
            "ir_url": entry.get("ir_url"),
            "news_url": entry.get("news_url"),
            "news_releases_path": entry.get("news_releases_path"),
            "news_path": entry.get("news_path"),
            "notes": entry.get("notes"),
        }
        has_changes = new_snapshot != original_snapshot
    else:
        entry = {"slug": slug, "name": name, "ticker": ticker, "ir_url": ir_url}
        if news_url:
            entry["news_url"] = news_url
        for field, value in listing_paths.items():
            if value:
                entry[field] = value
        sources.append(entry)
        action = "Added"
        has_changes = True

    print("\n--- Summary ---")
    print(f"slug:               {entry.get('slug')}")
    print(f"name:               {entry.get('name')}")
    print(f"ticker:             {entry.get('ticker')}")
    print(f"ir_url:             {entry.get('ir_url')}")
    print(f"news_url:           {entry.get('news_url', '(none)')}")
    print(f"news_releases_path: {entry.get('news_releases_path', '(none)')}")
    print(f"news_path:          {entry.get('news_path', '(none)')}")
    print(f"notes:              {entry.get('notes', '(none)')}")
    print("---------------")

    if not has_changes:
        print("No changes to existing entry.")

    if not confirm(f"{action} this entry in sources.yaml?", default=has_changes):
        print("Aborted. No changes written.")
        return

    sources.sort(key=lambda s: s.get("slug", ""))

    with open(SOURCES_PATH, "w") as f:
        yaml.dump(data, f)

    print(f"{action} {ticker} (slug: {slug}) in {SOURCES_PATH}")


if __name__ == "__main__":
    main()