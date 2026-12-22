"""Operator command: put right what versions before 1.0.1 stored wrong.

    python -m scripts.repair_values                      # lists, changes nothing
    python -m scripts.repair_values --json list.json     # the same list as JSON ("-": to stdout)
    python -m scripts.repair_values --write CODE         # writes what the list calls certain

Two things are looked for in every workspace:

- **Splits.** Splitting a Thing gave the new one its own purchase and left the
  whole purchase on the first, so "What it cost" counted the pieces twice.
  They are taken out of the first one's purchases.
- **Fields behind what they follow**, such as a field that follows the price
  and still shows the one before the last purchase. They take the value now.

Where the History does not prove the answer the line is under "Needs a look",
with the reason, and is not written. A field from there can be written too, if
you know it is wrong: ``--also KEY`` with the key its line shows.

The list ends with a code. ``--write`` takes that code and refuses when
anything the list was made from changed since: run the list again and read it.
Each workspace is one transaction, and every Thing changed gets a History
entry. Run twice, the second time finds nothing. Back up first
(docs/install/upgrading.md). Exit status: 0 done, 1 refused.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.things import repair, repair_followers, repair_splits
from app.contracts.asset_ids import asset_label


async def _read(session_factory: async_sessionmaker[AsyncSession]) -> list[repair.WorkspacePlan]:
    """Every workspace as of one moment, in a transaction that cannot write."""

    async with session_factory() as db:
        if db.get_bind().dialect.name == "postgresql":
            await db.connection(
                execution_options={
                    "isolation_level": "REPEATABLE READ",
                    "postgresql_readonly": True,
                }
            )
        try:
            return await repair.survey(db)
        finally:
            # What was read is used after the transaction ends.
            db.expunge_all()
            await db.rollback()


def code_of(plans: list[repair.WorkspacePlan]) -> str:
    """Names the whole list."""

    return hashlib.sha256(" ".join(plan.code for plan in plans).encode()).hexdigest()[:12]


def _name(thing: dict) -> str:
    return f"{thing['name']} ({asset_label(thing['asset_id'])})"


def _money(total: str | None, currency: str | None) -> str:
    return "no price" if total is None else f"{total} {currency}"


def _purchase(row: dict, which: str) -> str:
    return f"{row[which]['quantity']} for {_money(row[which]['total'], row['currency'])}"


def _split_lines(line: dict) -> list[str]:
    split_off = ", ".join(f"{part['count']} to {_name(part)}" for part in line["parts"])
    out = [f"  {_name(line['thing'])}" + (f": split off {split_off}" if split_off else "")]
    for row in line["purchases"]:
        if line["reason"] is None and row["is"] != row["will_be"]:
            out.append(f"    bought {_purchase(row, 'is')} -> {_purchase(row, 'will_be')}")
        elif line["reason"] is not None:
            out.append(f"    bought {_purchase(row, 'is')}")
    if line["reason"] is not None:
        out.append(f"    {repair_splits.REASONS[line['reason']]}")
    return out


def _field_lines(line: dict) -> list[str]:
    def shown(value: str | None) -> str:
        return "empty" if value is None else value

    out = [
        f"  {_name(line['thing'])}: {line['class']} → {line['field']}, follows {line['follows']}",
        f"    {shown(line['is'])} -> {shown(line['will_be'])}",
    ]
    if line["reason"] is not None:
        out += [f"    {repair_followers.REASONS[line['reason']]}", f"    key {line['key']}"]
    return out


def _print(workspaces: list[dict], out: TextIO) -> None:
    for workspace in workspaces:
        print(f"Workspace {workspace['name']}", file=out)
        for currency, cost in workspace["cost"].items():
            same = Decimal(cost["is"]) == Decimal(cost["will_be"])
            then = "" if same else f" -> {cost['will_be']} {currency}"
            print(f"  What it cost: {cost['is']} {currency}{then}", file=out)
        for title, certain in (("Certain", True), ("Needs a look", False)):
            for what, lines in (("splits", _split_lines), ("fields", _field_lines)):
                chosen = [one for one in workspace[what] if (one["reason"] is None) == certain]
                if chosen:
                    print(f"\n{title}, {what}: {len(chosen)}", file=out)
                    for line in chosen:
                        print("\n".join(lines(line)), file=out)
        print(
            f"\nSplit and right: {workspace['right']};"
            f" corrected by hand: {workspace['corrected_by_hand']}\n",
            file=out,
        )


async def repair_values(
    argv: Sequence[str] | None,
    session_factory: async_sessionmaker[AsyncSession],
    out: TextIO = sys.stdout,
) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.repair_values",
        description="List, and with --write put right, values stored wrong before 1.0.1.",
    )
    parser.add_argument("--json", metavar="FILE", help='write the list as JSON ("-": stdout)')
    parser.add_argument("--write", metavar="CODE", help="write the list this code ends")
    parser.add_argument(
        "--also",
        metavar="KEY",
        action="append",
        default=[],
        help='with --write: a field listed under "Needs a look" to write too (repeatable)',
    )
    options = parser.parse_args(argv)
    if options.also and options.write is None:
        parser.error("--also goes with --write")

    plans = await _read(session_factory)
    code = code_of(plans)
    if options.write is None:
        listed = {"code": code, "workspaces": [repair.in_words(plan) for plan in plans]}
        if options.json == "-":
            print(json.dumps(listed, ensure_ascii=False, indent=2), file=out)
            return 0
        if options.json is not None:
            Path(options.json).write_text(json.dumps(listed, ensure_ascii=False, indent=2))
        _print(listed["workspaces"], out)
        print("Nothing was changed.", file=out)
        if any(plan.certain_splits() or plan.certain_fields() for plan in plans):
            print(f"To write what is certain: --write {code}", file=out)
        return 0

    also = set(options.also)
    unknown = also - {line.key for plan in plans for line in plan.fields}
    if unknown:
        print(f"Not a field of the list: {', '.join(sorted(unknown))}", file=out)
        return 1
    todo = [plan for plan in plans if plan.certain_splits() or plan.certain_fields(also)]
    if not todo:
        print("Nothing to write.", file=out)
        return 0
    if code != options.write:
        print(
            "Something changed since that list was made, or the code is another one's."
            " Nothing was written: make the list again and read it.",
            file=out,
        )
        return 1
    status = 0
    for plan in todo:
        try:
            async with session_factory() as db, db.begin():
                await repair.write(db, plan, also)
        except repair.ChangedSince:
            status = 1
            print(f"Workspace {plan.name}: changed just now, nothing written. Try again.", file=out)
            continue
        print(
            f"Workspace {plan.name}: {len(plan.certain_splits())} split,"
            f" {len(plan.certain_fields(also))} fields written.",
            file=out,
        )
    return status


async def run(argv: Sequence[str] | None = None) -> int:
    from db.session import dispose_database, get_session

    try:
        return await repair_values(argv, get_session())
    finally:
        await dispose_database()


def main(argv: Sequence[str] | None = None) -> int:
    return asyncio.run(run(argv))


if __name__ == "__main__":
    sys.exit(main())
