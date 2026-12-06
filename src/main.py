"""Apify Actor entrypoint: CSV & JSON Cleaner + Profiler.

On the Apify platform this uses the Apify Python SDK. Locally (SDK not
installed, or --local flag) it reads an input JSON file and writes the
result JSON, so the whole flow can be tested offline with no
credentials and no network.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from src.cleaner import clean_data
else:
    from .cleaner import clean_data


async def run_actor() -> None:
    from apify import Actor

    async with Actor:
        actor_input = await Actor.get_input() or {}
        try:
            result = clean_data(actor_input)
        except ValueError as exc:
            Actor.log.error(str(exc))
            raise

        # Pay-per-event: one billable event per started 1,000 cleaned
        # rows. Charging is best-effort so a run never fails only
        # because the event is not configured yet in the monetization
        # plan; configure event "cleaned-1000-rows" before publishing.
        units = max(1, math.ceil(len(result["rows"]) / 1000))
        try:
            await Actor.charge("cleaned-1000-rows", count=units)
        except Exception as exc:  # noqa: BLE001 - log and continue
            Actor.log.warning(f"Charge skipped (event not configured?): {exc}")

        if result["rows"]:
            await Actor.push_data(result["rows"])
        await Actor.set_value(
            "OUTPUT",
            {
                "summary": result["summary"],
                "columnProfiles": result["columnProfiles"],
            },
        )
        await Actor.set_value("cleaned.csv", result["cleanedCsv"])
        Actor.log.info(
            "Done: %s input rows -> %s output rows",
            result["summary"]["inputRows"],
            result["summary"]["outputRows"],
        )


def run_local(input_path: str, output_path: str | None) -> int:
    actor_input = json.loads(Path(input_path).read_text(encoding="utf-8"))
    try:
        result = clean_data(actor_input)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if output_path:
        Path(output_path).write_text(text, encoding="utf-8")
        print(f"Wrote {output_path}")
    else:
        print(text)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CSV & JSON Cleaner + Profiler")
    parser.add_argument("--local", action="store_true", help="run offline")
    parser.add_argument("--input", default="examples/sample_input.json")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    if args.local:
        return run_local(args.input, args.output)

    try:
        import apify  # noqa: F401
    except ImportError:
        print(
            "Apify SDK not installed; running in local offline mode.",
            file=sys.stderr,
        )
        return run_local(args.input, args.output)

    asyncio.run(run_actor())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
