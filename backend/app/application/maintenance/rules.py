"""Maintenance rules: a name and a search (``class:SIM sim.expiry<+60d``).
Every Thing the search finds is under the rule on the Maintenance page,
found anew on each read, so a Thing that starts to match is there at once
and one that stops (its date edited) is gone. Only what someone did about a
Thing under a rule is stored (``maintenance_rule_things``):

- snoozed until a day: hidden before it, back on it if the search still
  finds it;
- ignored: hidden until someone undoes it.

A Thing's due day is its value of the first date the search compares
outside a ``-`` (``sim.expiry`` of ``sim.expiry<+60d``, ``warranty`` of
``warranty<today``), overdue once that day has passed; a search comparing no
date (``quantity<consumable.keep``) has each Thing it finds due today. Today
is the reader's (``thing_query.today``).

A bound counted from today is a lead time: ``sim.expiry<+80d`` finds a SIM
card 79 days before it expires, and that first day is the Thing's ``act_on``
(``thing_query.compiler.first_day``): 72 days before, it is 7 days late. A
written bound (``warranty<2027``) has none; a search comparing no date acts
today.

The daily notices (``tell_rules``, from ``digest.py``) tell an account of each
Thing a rule newly finds, once: ``maintenance_rule_notices`` holds the ones
told, and a Thing no longer found (snoozed, ignored, edited) leaves it, so it
is told of again when it comes back.

A muted rule still shows what it finds, but tells no one: no notification,
nothing counted in the digest or the nav's badge (``badge``). What it
finds meanwhile is kept as told, so unmuting it tells only of what comes
after.

A search that no longer reads (its class was deleted) finds nothing. An
unmuted rule with one is counted beside the badge's Things (``badge``), and
each account is told of it once per search (``_tell_unreadable``).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

from inator_backend_kit.context import OperationContext
from inator_backend_kit.notifications import Notifier
from sqlalchemy import ColumnElement, and_, delete, exists, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors, thing_query
from app.application.builtin_fields import BLOCK_SPECS
from app.application.maintenance.notices import MAINTENANCE_RULE
from app.application.thing_query.compiler import first_day
from app.application.thing_query.sections import TOP_LEVEL, resolve
from app.application.thing_query.syntax import All, Condition, Node
from app.application.thing_query.syntax import Any as AnyOf
from app.application.thing_query.today import search_today
from app.application.things import presenters, tree
from app.contracts.maintenance import (
    RULE_THINGS_MAX,
    RULES_MAX,
    MaintenanceRuleIn,
    MaintenanceRulePatch,
    MaintenanceRuleThingIn,
    RuleShow,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    MaintenanceRule,
    MaintenanceRuleNotice,
    MaintenanceRuleThing,
    Thing,
    ThingFieldValue,
)

# The names a notice lists before "and N more".
NOTICE_NAMES = 3
# A built-in field's name on the page, by its column.
_NAMES = {item.column: item.name for block in BLOCK_SPECS for item in block.fields}


# -- the search --------------------------------------------------------------


def _terms(node: Node | None) -> Iterator[Condition]:
    """The query's terms in order, those under a ``-`` left out."""

    if isinstance(node, Condition):
        yield node
    elif isinstance(node, (All, AnyOf)):
        for item in node.items:
            yield from _terms(item)


class Due:
    """The date a rule's search compares, as a column of each Thing: a
    built-in date (``Date``) or a date field's value (``2026-11-29`` text)."""

    def __init__(self, term: Condition, name: str, value: ColumnElement, as_text: bool) -> None:
        self.term = term
        # The terms ``act_on`` reads: this one, and every other on its date that
        # the whole search needs too (``expiry>today expiry<+30d``).
        self.terms = [term]
        self.key = term.written
        # The field's name on the page: "Expiry", "Warranty until".
        self.name = name
        self.value = value
        self.as_text = as_text

    def _day(self, day: date) -> object:
        return day.isoformat() if self.as_text else day

    def before(self, day: date) -> ColumnElement[bool]:
        return self.value < self._day(day)

    def on(self, day: date) -> ColumnElement[bool]:
        return self.value == self._day(day)

    def act_on(self, day: date | None, today: date) -> date | None:
        """The first day the search finds a Thing whose date is ``day``: the
        latest first day of its terms on that date, as they must all find it;
        ``None`` when none of them has one, or the date is only under an ``OR``."""

        if day is None:
            return None
        days = [found for term in self.terms if (found := first_day(term, day, today))]
        return max(days, default=None)

    def read(self, value: Any) -> date | None:
        if value is None or value == "":
            return None
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            return None


def _needed(node: Node | None) -> Iterator[Condition]:
    """The terms the whole search needs: none under an ``OR`` or a ``-``."""

    if isinstance(node, Condition):
        yield node
    elif isinstance(node, All):
        for item in node.items:
            yield from _needed(item)


def due_of(query: thing_query.Query) -> Due | None:
    """The first date ``query`` compares outside a ``-``, one the whole search
    needs before one under an ``OR``; ``None`` for none."""

    due = _first_due(query, _needed(query.node)) or _first_due(query, _terms(query.node))
    if due is not None:
        key = tuple(part.casefold() for part in due.term.key)
        same = [
            term
            for term in _needed(query.node)
            if not term.total and tuple(part.casefold() for part in term.key) == key
        ]
        # A date only under an ``OR`` may not be why the search finds a Thing:
        # it has no first day to act on.
        due.terms = same if any(term is due.term for term in same) else []
    return due


def _first_due(query: thing_query.Query, terms: Iterator[Condition]) -> Due | None:
    for term in terms:
        if term.total or term.op in ("filled", "empty", "any"):
            continue
        if len(term.key) == 1:
            about = TOP_LEVEL.get(term.key[0].casefold())
            if about is not None and about.type == "date" and not about.instant:
                return Due(term, _NAMES[about.column], getattr(Thing, about.column), False)
            continue
        try:
            resolved = resolve(query.catalog, term.key[0], term.key[1], *term.key_spans)
        except thing_query.QueryError:
            continue
        if resolved.column is not None:
            about = resolved.column
            if about.type == "date" and not about.instant:
                return Due(term, _NAMES[about.column], getattr(Thing, about.column), False)
            continue
        assert resolved.found is not None
        _cls, item = resolved.found
        if item.type == "date":
            value = (
                select(ThingFieldValue.text_value)
                .where(
                    ThingFieldValue.workspace_id == query.workspace_id,
                    ThingFieldValue.thing_id == Thing.id,
                    ThingFieldValue.field_id == item.id,
                )
                .correlate(Thing)
                .scalar_subquery()
            )
            return Due(term, item.name, value, as_text=True)
    return None


async def _read(
    db: AsyncSession, workspace_id: UUID, text: str, today: date
) -> tuple[thing_query.Query, ColumnElement[bool]]:
    """The rule's search and its condition; raises ``QueryError``."""

    query = await thing_query.read(db, workspace_id, text, today=today)
    if query.node is None:
        # Every Thing would match. None is saved so; an upgrade left some.
        raise thing_query.QueryError("This rule has no search", 0, 0)
    return query, query.condition()


async def _check(db: AsyncSession, workspace_id: UUID, text: str) -> None:
    """A search sent for a rule reads, as the Things page reads it."""

    try:
        query, _condition = await _read(db, workspace_id, text, await search_today(db))
        query.sorts()
    except thing_query.QueryError as error:
        raise errors.query_invalid(error.message, error.start, error.end) from None


def _hidden(rule_id: UUID, today: date) -> ColumnElement[bool]:
    """The Thing is snoozed past ``today`` or ignored under the rule."""

    return exists().where(
        MaintenanceRuleThing.rule_id == rule_id,
        MaintenanceRuleThing.thing_id == Thing.id,
        or_(MaintenanceRuleThing.ignored, MaintenanceRuleThing.snoozed_until > today),
    )


def _found(rule: MaintenanceRule, condition: ColumnElement[bool], today: date):
    """What the rule finds now, less the snoozed and ignored."""

    return select(Thing).where(
        Thing.workspace_id == rule.workspace_id, condition, not_(_hidden(rule.id, today))
    )


# -- reads -------------------------------------------------------------------


async def _owned(
    db: AsyncSession, workspace_id: UUID, rule_id: UUID, *, for_update: bool = False
) -> MaintenanceRule:
    """The workspace's rule. ``for_update``: locked, so that writes to one
    rule, and to the Things under it, go one at a time; one deleted
    meanwhile is not found."""

    rule = await db.get(
        MaintenanceRule, rule_id, with_for_update=for_update, populate_existing=for_update
    )
    if rule is None or rule.workspace_id != workspace_id:
        raise errors.maintenance_rule_not_found()
    return rule


def _snoozed(rule_id: UUID, today: date) -> ColumnElement[bool]:
    return and_(
        MaintenanceRuleThing.rule_id == rule_id,
        not_(MaintenanceRuleThing.ignored),
        MaintenanceRuleThing.snoozed_until > today,
    )


def _ignored(rule_id: UUID) -> ColumnElement[bool]:
    return and_(MaintenanceRuleThing.rule_id == rule_id, MaintenanceRuleThing.ignored)


async def rule_out(db: AsyncSession, rule: MaintenanceRule, today: date) -> dict:
    """The rule with its counts as of ``today``."""

    snoozed, ignored = (
        await db.execute(
            select(
                func.count().filter(_snoozed(rule.id, today)),
                func.count().filter(_ignored(rule.id)),
            ).where(MaintenanceRuleThing.rule_id == rule.id)
        )
    ).one()
    out = {
        "id": rule.id,
        "name": rule.name,
        "q": rule.q,
        "muted": rule.muted,
        "due_key": None,
        "due_name": None,
        "matching": 0,
        "overdue": 0,
        "snoozed": snoozed,
        "ignored": ignored,
        "problem": None,
        "created_at": rule.created_at,
        "updated_at": rule.updated_at,
    }
    try:
        query, condition = await _read(db, rule.workspace_id, rule.q, today)
    except thing_query.QueryError as error:
        out["problem"] = {"message": error.message, "start": error.start, "end": error.end}
        return out
    due = due_of(query)
    found = _found(rule, condition, today).subquery()
    if due is None:
        out["matching"] = await db.scalar(select(func.count()).select_from(found))
        return out
    out["due_key"], out["due_name"] = due.key, due.name
    statement = _found(rule, condition, today).with_only_columns(
        func.count(), func.count().filter(due.before(today))
    )
    out["matching"], out["overdue"] = (await db.execute(statement)).one()
    return out


async def list_rules(workspace: OperationContext, db: AsyncSession) -> dict:
    today = await search_today(db)
    rules = (
        await db.execute(
            select(MaintenanceRule)
            .where(MaintenanceRule.workspace_id == workspace.workspace_id)
            .order_by(func.lower(MaintenanceRule.name), MaintenanceRule.id)
        )
    ).scalars()
    return {"items": [await rule_out(db, rule, today) for rule in rules], "today": today}


async def get_rule(rule_id: UUID, workspace: OperationContext, db: AsyncSession) -> dict:
    rule = await _owned(db, workspace.workspace_id, rule_id)
    return await rule_out(db, rule, await search_today(db))


async def rule_things(
    rule_id: UUID, show: RuleShow, workspace: OperationContext, db: AsyncSession
) -> dict:
    """The Things under the rule, by due day (the undated last), then name."""

    workspace_id = workspace.workspace_id
    rule = await _owned(db, workspace_id, rule_id)
    today = await search_today(db)
    empty = {"items": [], "total": 0, "today": today}
    try:
        query, condition = await _read(db, workspace_id, rule.q, today)
    except thing_query.QueryError:
        query = condition = None
    due = due_of(query) if query is not None else None
    due_value = due.value if due is not None else None
    state = (MaintenanceRuleThing.snoozed_until, MaintenanceRuleThing.ignored)
    if show == "matching":
        if condition is None:
            return empty
        statement = _found(rule, condition, today)
        state = ()
    else:
        statement = (
            select(Thing)
            .join(
                MaintenanceRuleThing,
                (MaintenanceRuleThing.thing_id == Thing.id)
                & (MaintenanceRuleThing.workspace_id == Thing.workspace_id),
            )
            .where(
                Thing.workspace_id == workspace_id,
                _snoozed(rule.id, today) if show == "snoozed" else _ignored(rule.id),
            )
        )
    total = await db.scalar(statement.with_only_columns(func.count()))
    columns = [*state, *([due_value] if due_value is not None else [])]
    order = [due_value.is_(None), due_value] if due_value is not None else []
    rows = list(
        await db.execute(
            statement.add_columns(*columns)
            .options(selectinload(Thing.tags))
            .order_by(*order, Thing.name_key, Thing.id)
            .limit(RULE_THINGS_MAX)
        )
    )
    things = [row[0] for row in rows]
    summaries = {
        summary["id"]: summary for summary in await presenters.summaries(db, workspace_id, things)
    }
    items = []
    for row in rows:
        thing, rest = row[0], list(row[1:])
        snoozed_until, ignored = (rest.pop(0), rest.pop(0)) if state else (None, False)
        if due is not None:
            due_on = due.read(rest.pop(0))
            act_on = due.act_on(due_on, today)
        else:
            # A search comparing no date (``quantity<consumable.keep``): what it
            # finds is due now, for as long as it finds it.
            due_on = act_on = today if show == "matching" and condition is not None else None
        items.append(
            {
                "thing": summaries[thing.id],
                "due_on": due_on,
                "overdue": due_on is not None and due_on < today,
                "act_on": act_on,
                "snoozed_until": snoozed_until
                if snoozed_until is not None and snoozed_until > today
                else None,
                "ignored": bool(ignored),
            }
        )
    return {"items": items, "total": total, "today": today}


# -- writes ------------------------------------------------------------------


async def create_rule(
    payload: MaintenanceRuleIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> dict:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # One at a time, so the count holds; and after a rename under way
        # (``stored_searches``), so the search is checked with the new names.
        await tree.lock_tree(db, workspace_id)
        held = await db.scalar(
            select(func.count()).where(MaintenanceRule.workspace_id == workspace_id)
        )
        if (held or 0) >= RULES_MAX:
            raise errors.maintenance_rule_limit(RULES_MAX)
        await _check(db, workspace_id, payload.q)
        actor = workspace.actor_id if isinstance(workspace.actor_id, UUID) else None
        rule = MaintenanceRule(
            workspace_id=workspace_id,
            name=payload.name,
            q=payload.q,
            muted=payload.muted,
            created_by_id=actor,
            updated_by_id=actor,
        )
        db.add(rule)
        await db.flush()
        await db.refresh(rule)
        result = await rule_out(db, rule, await search_today(db))
        await uow.commit()
        return result


async def update_rule(
    rule_id: UUID,
    payload: MaintenanceRulePatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> dict:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        if payload.q is not None:
            await tree.lock_tree(db, workspace_id)
        rule = await _owned(db, workspace_id, rule_id, for_update=True)
        if payload.name is not None:
            rule.name = payload.name
        if payload.q is not None and payload.q != rule.q:
            await _check(db, workspace_id, payload.q)
            rule.q = payload.q
        if payload.muted is not None:
            rule.muted = payload.muted
        if isinstance(workspace.actor_id, UUID):
            rule.updated_by_id = workspace.actor_id
        await db.flush()
        await db.refresh(rule)
        result = await rule_out(db, rule, await search_today(db))
        await uow.commit()
        return result


async def delete_rule(
    rule_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    async with uow_factory() as uow:
        rule = await _owned(db, workspace.workspace_id, rule_id, for_update=True)
        await db.delete(rule)
        await uow.commit()


async def set_thing(
    rule_id: UUID,
    thing_id: UUID,
    payload: MaintenanceRuleThingIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> dict:
    """Snoozes, ignores or restores one Thing under the rule."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await _owned(db, workspace_id, rule_id, for_update=True)
        # Kept from being deleted until this is saved, not from being edited.
        thing = await db.get(Thing, thing_id, with_for_update={"read": True, "key_share": True})
        if thing is None or thing.workspace_id != workspace_id:
            raise errors.thing_not_found()
        row = await db.get(MaintenanceRuleThing, (rule_id, thing_id), with_for_update=True)
        if payload.snoozed_until is None and not payload.ignored:
            if row is not None:
                await db.delete(row)
        else:
            if row is None:
                row = MaintenanceRuleThing(
                    workspace_id=workspace_id, rule_id=rule_id, thing_id=thing_id
                )
                db.add(row)
            row.snoozed_until = payload.snoozed_until
            row.ignored = payload.ignored
        await db.flush()
        await uow.commit()
    return {
        "rule_id": rule_id,
        "thing_id": thing_id,
        "snoozed_until": payload.snoozed_until,
        "ignored": payload.ignored,
    }


# -- notices -----------------------------------------------------------------


def rule_link(workspace_id: UUID, rule_id: UUID | None = None) -> str:
    query = {"view": "rules", **({"rule": str(rule_id)} if rule_id else {})}
    return f"/maintenance?{urlencode({**query, 'workspace': str(workspace_id)})}"


def _names(names: list[str]) -> str:
    shown = ", ".join(names[:NOTICE_NAMES])
    more = len(names) - NOTICE_NAMES
    return f"{shown} and {more} more" if more > 0 else shown


async def tell_rules(
    db: AsyncSession,
    notifier: Notifier,
    *,
    user_id: UUID,
    workspace_id: UUID,
    today: date,
    instant: datetime,
) -> tuple[set[UUID], set[UUID], set[UUID]]:
    """Tells the account of the Things each rule of the workspace newly
    finds, one notification per rule, and forgets the ones it no longer
    finds. Returns the Things the rules find overdue, those due today (and
    overdue under no rule), and those they newly find. A muted rule's new
    Things are kept as told without a word or a count."""

    overdue: set[UUID] = set()
    due_today: set[UUID] = set()
    new: set[UUID] = set()
    rules = (
        await db.execute(
            select(MaintenanceRule)
            .where(MaintenanceRule.workspace_id == workspace_id)
            .order_by(MaintenanceRule.id)
        )
    ).scalars()
    for rule in list(rules):
        try:
            query, condition = await _read(db, workspace_id, rule.q, today)
        except thing_query.QueryError as error:
            # A search that no longer reads finds nothing; told ones are forgotten.
            found: dict[UUID, tuple[str, date | None]] = {}
            if not rule.muted:
                await _tell_unreadable(db, notifier, user_id, rule, error, instant)
        else:
            due = due_of(query)
            statement = _found(rule, condition, today).with_only_columns(
                Thing.id, Thing.name, *([due.value] if due is not None else [])
            )
            found = {
                row[0]: (row[1], due.read(row[2]) if due is not None else None)
                for row in await db.execute(statement.order_by(Thing.name_key, Thing.id))
            }
        told = set(
            (
                await db.execute(
                    select(MaintenanceRuleNotice.thing_id).where(
                        MaintenanceRuleNotice.user_id == user_id,
                        MaintenanceRuleNotice.rule_id == rule.id,
                    )
                )
            ).scalars()
        )
        gone = told - found.keys()
        if gone:
            await db.execute(
                delete(MaintenanceRuleNotice).where(
                    MaintenanceRuleNotice.user_id == user_id,
                    MaintenanceRuleNotice.rule_id == rule.id,
                    MaintenanceRuleNotice.thing_id.in_(gone),
                )
            )
        fresh = [thing_id for thing_id in found if thing_id not in told]
        db.add_all(
            MaintenanceRuleNotice(user_id=user_id, rule_id=rule.id, thing_id=thing_id)
            for thing_id in fresh
        )
        await db.flush()
        if rule.muted:
            continue
        overdue.update(id_ for id_, (_n, day) in found.items() if day is not None and day < today)
        due_today.update(id_ for id_, (_n, day) in found.items() if day == today)
        new.update(fresh)
        if fresh:
            await _tell(db, notifier, user_id, workspace_id, rule, fresh, found, today, instant)
    return overdue, due_today - overdue, new


async def _tell_unreadable(
    db: AsyncSession,
    notifier: Notifier,
    user_id: UUID,
    rule: MaintenanceRule,
    error: thing_query.QueryError,
    instant: datetime,
) -> None:
    # The same search is told of once; one edited since and no better, again.
    search = hashlib.sha256(rule.q.encode()).hexdigest()[:16]
    await notifier.notify(
        db,
        user_id=user_id,
        event=MAINTENANCE_RULE,
        title="{rule}",
        body="This rule no longer works: {problem}",
        texts={"rule": rule.name, "problem": error.message},
        url=rule_link(rule.workspace_id, rule.id),
        dedupe_key=f"rule-unreadable:{rule.id}:{search}",
        tag=f"maintenance.rule:{rule.id}",
        workspace_id=rule.workspace_id,
        now=instant,
    )


async def _tell(
    db: AsyncSession,
    notifier: Notifier,
    user_id: UUID,
    workspace_id: UUID,
    rule: MaintenanceRule,
    fresh: list[UUID],
    found: dict[UUID, tuple[str, date | None]],
    today: date,
    instant: datetime,
) -> None:
    common = {
        "user_id": user_id,
        "event": MAINTENANCE_RULE,
        "dedupe_key": f"rule:{rule.id}:{today}",
        "tag": f"maintenance.rule:{rule.id}",
        "workspace_id": workspace_id,
        "now": instant,
    }
    if len(fresh) == 1:
        name, day = found[fresh[0]]
        if day is None:
            body, dates = "Now matches this rule", {}
        elif day < today:
            body, dates = "Overdue since {day:date}", {"day": day}
        elif day == today:
            body, dates = "Due today", {}
        else:
            body, dates = "Due {day:date}", {"day": day}
        await notifier.notify(
            db,
            title="{rule} · {thing}",
            body=body,
            texts={"rule": rule.name, "thing": name},
            dates=dates,
            url=f"/things/{fresh[0]}?{urlencode({'workspace': str(workspace_id)})}",
            **common,
        )
        return
    await notifier.notify(
        db,
        title="{rule}",
        body="{count} things now match: {names}",
        texts={
            "rule": rule.name,
            "count": str(len(fresh)),
            "names": _names([found[thing_id][0] for thing_id in fresh]),
        },
        url=rule_link(workspace_id, rule.id),
        **common,
    )


async def badge(db: AsyncSession, workspace_id: UUID, today: date) -> tuple[set[UUID], int]:
    """The Things the workspace's unmuted rules find on ``today``, less each
    rule's snoozed and ignored ones: what the Rules tab lists, each Thing
    once however many rules find it. And how many of those rules have a search
    that no longer reads, and so find nothing."""

    found: set[UUID] = set()
    unreadable = 0
    rules = (
        await db.execute(
            select(MaintenanceRule).where(
                MaintenanceRule.workspace_id == workspace_id, not_(MaintenanceRule.muted)
            )
        )
    ).scalars()
    for rule in list(rules):
        try:
            _query, condition = await _read(db, workspace_id, rule.q, today)
        except thing_query.QueryError:
            unreadable += 1
            continue
        statement = _found(rule, condition, today).with_only_columns(Thing.id)
        found.update((await db.execute(statement)).scalars())
    return found, unreadable


async def has_rules(db: AsyncSession, workspace_id: UUID) -> bool:
    return bool(
        await db.scalar(select(exists().where(MaintenanceRule.workspace_id == workspace_id)))
    )
