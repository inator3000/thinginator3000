"""A parsed query as one SQL condition on ``Thing``: every value a bound
parameter, every subquery held to the workspace.

Each condition is true or false, never NULL, so that ``-term`` keeps exactly
the Things ``term`` leaves out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_FLOOR, Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Numeric,
    Select,
    String,
    and_,
    cast,
    func,
    literal,
    not_,
    or_,
    select,
    true,
)
from sqlalchemy.orm import aliased

from app.application.classes.state import needs_attention_clause
from app.application.classes.values import boolean_text, option_of
from app.application.maintenance import due as due_rules
from app.application.thing_query.catalog import Catalog, ClassRef, FieldRef, ListRef, ref_key
from app.application.thing_query.layout import layout_of
from app.application.thing_query.sections import PRICE, TOP_LEVEL, Column, column_key, resolve
from app.application.thing_query.sorting import sort_terms
from app.application.thing_query.syntax import (
    All,
    Any,
    Condition,
    FieldNamed,
    NameNotFound,
    Node,
    Not,
    QueryError,
    Span,
    Text,
    field_named,
    walk,
)
from app.application.thing_query.totals import Totals, resolve_total, total_key
from app.application.things.tags import tagged_things
from app.contracts.asset_ids import parse_asset_id
from app.contracts.currencies import is_currency
from db.models import (
    THING_STATUSES,
    ClassField,
    ListItem,
    Thing,
    ThingClassLink,
    ThingFieldValue,
    ThingFile,
    ThingTag,
    name_key,
)

MAX_NUMBER = Decimal("1e18")
# Every number a Thing holds is a multiple of this: a number field keeps six
# decimals, a price two, a quantity none.
_STEP = Decimal(1).scaleb(-max(Thing.price.type.scale, ThingFieldValue.number_value.type.scale))
# Keys of one part, and what each is about.
KEYS = {
    "class": "class",
    "status": "status",
    "tag": "tag",
    "place": "place",
    "is": "is",
    "name": "name",
    # The built-in fields by their key and aliases (``builtin_fields``):
    # ``maker`` and ``manufacturer`` are one key.
    **{name: column.key for name, column in TOP_LEVEL.items()},
    "added": "added",
    "changed": "changed",
    "link": "link",
    "currency": "currency",
    "notes": "notes",
    # The asset id, whole: ``asset:000-123``.
    "asset": "asset",
    # A list's Things, by its name: ``list:"Wish list"``.
    "list": "list",
    # Anywhere inside a Thing of that name, any Thing: ``in:"Gaming PC"``.
    "in": "in",
    # Directly inside: ``parent:rack``; ``!parent`` at the top level.
    "parent": "parent",
    # ``has:photo``, ``has:children``.
    "has": "has",
    # ``maintenance:due``, ``maintenance:overdue``, ``maintenance:*``.
    "maintenance": "maintenance",
    # Orders what the rest finds (``sorting.py``); finds every Thing.
    "sort": "sort",
    # How a list shows what the rest finds (``layout.py``); finds every Thing.
    "layout": "layout",
}
# The text columns free text reads.
_COLUMNS = {
    "manufacturer": Thing.manufacturer,
    "model": Thing.model,
    "serial_number": Thing.serial_number,
}
# ``key:>value``: a comparison written after the colon, as the help shows it.
_AFTER_COLON = re.compile(r"(>=|<=|>|<)(.+)", re.DOTALL)
# ``1000eur``: an amount in one currency (ISO 4217, any case).
_IN_CURRENCY = re.compile(r"(.*?)\s*([A-Za-z]{3})", re.DOTALL)
_DATE = re.compile(r"(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?")
# ``-7d``, ``-4w``, ``-12m``, ``-1y``: so many days, weeks, months or years
# ago; ``+30d`` and the like that long ahead.
_RELATIVE = re.compile(r"([-+])(\d{1,4})([dwmy])", re.IGNORECASE)
RELATIVE_OPS = "A relative date (-7d, +30d) is compared with :, >, >=, < or <=; : is from then on"
# The day the search runs on, where a date is written (``expiry<today``).
TODAY = "today"


def like_pattern(text: str, *, anywhere: bool = True) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%" if anywhere else escaped


def _contains(column: ColumnElement, text: str) -> ColumnElement[bool]:
    return func.coalesce(column, "").ilike(like_pattern(text), escape="\\")


def _equals(column: ColumnElement, text: str) -> ColumnElement[bool]:
    # ILIKE with no wildcard: equal in any case.
    return func.coalesce(column, "").ilike(like_pattern(text, anywhere=False), escape="\\")


def _non_blank(column: ColumnElement) -> ColumnElement[bool]:
    return func.trim(func.coalesce(column, "")) != ""


def number(text: str, unit: str | None = None) -> Decimal | None:
    """``text`` as a number (``12``, ``-1.5``, ``1,5``), a trailing ``unit``
    allowed (``12GB`` for a field in GB); ``None`` if it is not one."""

    text = text.strip()
    if unit and text.casefold().endswith(unit.casefold()):
        text = text[: -len(unit)].strip()
    try:
        value = Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None
    if not value.is_finite() or abs(value) >= MAX_NUMBER:
        return None
    below = value.quantize(_STEP, rounding=ROUND_FLOOR)
    if below != value:
        # Finer than any value a Thing holds, so strictly between two of them:
        # it compares with every one as their midpoint does, which a database
        # can bind (PostgreSQL's driver cannot 1e-99999, SQLite reads it as 0).
        return below + _STEP / 2
    return below


def _number(value: Decimal) -> ColumnElement[Decimal]:
    # A plain NUMERIC, not the column's type: as NUMERIC(14,2) PostgreSQL rounds
    # it first (price>9.999 missed 10.00) and refuses one longer than the column.
    return literal(value, Numeric())


def _fail(message: str, span: Span) -> QueryError:
    return QueryError(message, span.start, span.end)


def _missing(message: str, span: Span) -> NameNotFound:
    return NameNotFound(message, span.start, span.end)


def period(text: str) -> tuple[date, date] | None:
    """``2025``, ``2025-06`` or ``2025-06-14`` as the days it covers, the
    end excluded; ``None`` if it is not one."""

    match = _DATE.fullmatch(text.strip())
    if match is None:
        return None
    year, month, day = (int(part) if part else None for part in match.groups())
    assert year is not None
    if not 1 <= year < 9999:
        return None
    try:
        if month is None:
            return date(year, 1, 1), date(year + 1, 1, 1)
        if day is None:
            start = date(year, month, 1)
            return start, date(year + month // 12, month % 12 + 1, 1)
        start = date(year, month, day)
    except ValueError:
        return None
    return start, start + timedelta(days=1)


def relative_date(text: str, now: datetime) -> datetime | None:
    """``-7d``, ``-4w``, ``-12m`` or ``-1y`` as the instant that long before
    ``now``, ``+30d`` and the like that long after it (a month away from the
    31st is the month's last day); ``None`` if it is not one. Raises
    ``ValueError`` for one before the year 1 or after 9999."""

    match = _RELATIVE.fullmatch(text.strip())
    if match is None:
        return None
    sign = -1 if match.group(1) == "-" else 1
    count, unit = sign * int(match.group(2)), match.group(3).casefold()
    if unit in ("d", "w"):
        try:
            return now + timedelta(days=count * (7 if unit == "w" else 1))
        except OverflowError:
            raise ValueError(text) from None
    months = now.year * 12 + now.month - 1 + count * (12 if unit == "y" else 1)
    year, month = divmod(months, 12)
    if year < 1:
        raise ValueError(text)
    last = (date(year + month // 11, (month + 1) % 12 + 1, 1) - timedelta(days=1)).day
    return now.replace(year=year, month=month + 1, day=min(now.day, last))


def _days_from(text: str, day: date) -> tuple[date, date] | None:
    """The days a date term's ``text`` names when the search runs on ``day``
    (``+80d``: that one day, ``today``: ``day``), as ``_dated`` reads them for
    a date; ``None`` for a value that names the same days on any day (a
    written date, another field)."""

    point = relative_date(text, datetime.combine(day, time.min, tzinfo=UTC))
    if point is not None:
        return point.date(), point.date() + timedelta(days=1)
    if text.strip().casefold() == TODAY:
        return day, day + timedelta(days=1)
    return None


def first_day(node: Condition, value: date, today: date) -> date | None:
    """The first day a date term with a bound counted from the reader's day
    finds ``value``: ``expiry<+80d`` finds a date from 79 days before it on
    (``<=+80d`` from 80 days before), ``expiry<+3m`` steps
    months as the search does. ``None`` where the term has no such upper bound:
    a written date (it finds the value on every day or none), ``>-30d`` (it
    finds it from no first day), ``!=``. ``today`` is where the search for that
    day starts; the day returned may be before or after it."""

    try:
        op, text, _span = compared(node)
        ends = ranged(node)
    except QueryError:
        return None
    if ends is not None:
        # ``a..b``: up to the end of ``b``.
        op, text = "<=", ends[1][0]
    elif op in (":", "=") and text.strip().casefold() == TODAY:
        op = "<="
    if op not in ("<", "<="):
        return None

    def found_on(day: date) -> bool | None:
        days = _days_from(text, day)
        if days is None:
            return None
        return value < (days[0] if op == "<" else days[1])

    try:
        days = _days_from(text, today)
        if days is None:
            return None
        # The bound moves with the day and never back, so the first day is
        # where it passes ``value``: as far before ``value`` as the bound is
        # after the day, give or take a month's short end.
        ahead = ((days[0] if op == "<" else days[1]) - today).days
        day = value - timedelta(days=ahead - 1)
        while found_on(day - timedelta(days=1)):
            day -= timedelta(days=1)
        while not found_on(day):
            day += timedelta(days=1)
    except ValueError, OverflowError:
        return None
    return day


def compared(node: Condition) -> tuple[str, str, Span]:
    """The term's operator, value and the value's span, ``key:>value`` read as
    ``key>value`` (a quoted value stays as written)."""

    assert node.value is not None and node.value_span is not None
    span = node.value_span
    quoted = span.end - span.start != len(node.value)
    match = _AFTER_COLON.fullmatch(node.value) if node.op == ":" and not quoted else None
    if match is None:
        return node.op, node.value, span
    op, value = match.groups()
    return op, value, Span(span.start + len(op), span.end)


def ranged(node: Condition) -> tuple[tuple[str, Span], tuple[str, Span]] | None:
    """``key:a..b``: its two ends with their spans; ``None`` for one value (a
    quoted one is always one). Raises ``QueryError`` for a range after another
    operator or with an end missing."""

    op, text, span = compared(node)
    quoted = node.value_span is not None and span.end - span.start != len(text)
    low, dots, high = text.partition("..")
    if quoted or not dots:
        return None
    if op not in (":", "="):
        raise _fail(f"A range goes after :, as in {'.'.join(node.key)}:1..5", node.span)
    if not low.strip() or not high.strip():
        raise _fail("Put a value on each side of ..", span)
    at = span.start + len(low) + len(dots)
    return (low, Span(span.start, span.start + len(low))), (high, Span(at, span.end))


def _with_currency(text: str, span: Span) -> tuple[str, Span, str | None, Span | None]:
    """``1000eur`` as ``1000`` and ``EUR``, with their spans; a plain amount has none."""

    match = _IN_CURRENCY.fullmatch(text)
    if match is None or not match.group(1).strip():
        return text, span, None, None
    amount = match.group(1)
    start = span.start + text.rindex(match.group(2))
    return (
        amount,
        Span(span.start, span.start + len(amount)),
        match.group(2).upper(),
        Span(start, start + 3),
    )


class _Compiler:
    def __init__(
        self,
        catalog: Catalog,
        workspace_id: UUID,
        totals: Totals | None = None,
        today: date | None = None,
    ) -> None:
        self.catalog = catalog
        self.workspace_id = workspace_id
        self.walks = 0
        # ``total(...)``: one walk of the tree for every one of them.
        self.totals = totals or Totals(workspace_id)
        # What a relative date (``added>-7d``, ``warranty<+30d``) counts from, once per query:
        # this moment for ``added`` and ``changed``, the reader's day (``today``) for a date.
        self.now = datetime.now(UTC)
        self.today = today or self.now.date()

    def known(self, currency: str) -> bool:
        """An ISO 4217 code, or one a Thing here was priced in before."""

        return is_currency(currency) or currency in self.catalog.currencies

    def node(self, node: Node) -> ColumnElement[bool]:
        if isinstance(node, All):
            return and_(*(self.node(item) for item in without_overridden(node.items, self.catalog)))
        if isinstance(node, Any):
            return or_(*(self.node(item) for item in node.items))
        if isinstance(node, Not):
            return not_(self.node(node.item))
        if isinstance(node, Text):
            return self.text(node)
        return self.condition(node)

    # -- free text ---------------------------------------------------------

    def text(self, node: Text) -> ColumnElement[bool]:
        """Name, maker, model, serial number, a class field's value, or the
        asset id (``000-001``, ``000001`` or ``1``)."""

        value = node.value.strip()
        if not value:
            return true()
        matches: list[ColumnElement[bool]] = [
            Thing.name_key.like(like_pattern(name_key(value)), escape="\\"),
            *(_contains(column, value) for column in _COLUMNS.values()),
            Thing.id.in_(
                select(ThingFieldValue.thing_id).where(
                    ThingFieldValue.workspace_id == self.workspace_id,
                    ThingFieldValue.text_value.ilike(like_pattern(value), escape="\\"),
                    # A yes/no's true or false is no word of the Thing's.
                    ThingFieldValue.field_id.not_in(
                        select(ClassField.id).where(
                            ClassField.workspace_id == self.workspace_id,
                            ClassField.field_type == "boolean",
                        )
                    ),
                )
            ),
        ]
        as_number = number(value)
        if as_number is not None:
            matches.append(
                Thing.id.in_(
                    select(ThingFieldValue.thing_id).where(
                        ThingFieldValue.workspace_id == self.workspace_id,
                        ThingFieldValue.number_value == _number(as_number),
                    )
                )
            )
        asset_id = parse_asset_id(value)
        if asset_id is not None:
            matches.append(func.coalesce(Thing.asset_id, 0) == asset_id)
        return or_(*matches)

    # -- key op value ------------------------------------------------------

    def condition(self, node: Condition) -> ColumnElement[bool]:
        other = field_named(node)
        if other is not None:
            fields = self.fields(node, other)
            if fields is not None:
                return fields
        if node.total:
            return self.total(node)
        if len(node.key) == 2:
            return self.dotted(node)
        key = node.key[0].casefold()
        about = KEYS.get(key)
        if about is None:
            raise _fail(
                f'There is no key "{node.key[0]}". A class field is class.field; '
                "to search for this text, put it in quotes",
                node.key_spans[0],
            )
        if node.op == "any" or about in ("sort", "layout"):
            return true()
        if about == "class":
            return self.of_class(node)
        if about == "status":
            return self.status(node)
        if about == "tag":
            return self.tag(node)
        if about == "place":
            return self.place(node)
        if about == "in":
            return self.inside(node)
        if about == "parent":
            return self.parent(node)
        if about == "has":
            return self.has(node)
        if about == "maintenance":
            return self.maintenance(node)
        if about == "list":
            return self.of_list(node)
        if about == "is":
            return self.kind(node)
        if about == "asset":
            return self.asset(node)
        if about == "name":
            self._ops(node, (":", "="), "name")
            value = name_key(node.value or "")
            if node.op == ":":
                return Thing.name_key.like(like_pattern(value), escape="\\")
            return Thing.name_key == value
        return self.column(node, TOP_LEVEL[key], key)

    # -- field against field ---------------------------------------------

    def fields(self, node: Condition, other: FieldNamed) -> ColumnElement[bool] | None:
        """``quantity<consumable.keep``, ``warranty<purchase.bought``: two fields
        of the same Thing, a number with a number, a date with a date; a Thing
        without either value is not found. ``None`` where the value names no
        field of one part (``price<1000eur``, ``warranty<today``): a value."""

        right = self._operand(other.key, other.key_spans)
        if right is None:
            return None
        if node.total:
            raise _fail(f"{node.written} is compared with a number, not a field", other.span)
        left = self._operand(node.key, node.key_spans)
        written = Span(node.key_spans[0].start, node.key_spans[-1].end)
        if left is None:
            raise _fail(f"{node.written} is no field to compare with {other.written}", written)
        for side, span in ((left, written), (right, other.span)):
            if side.type not in ("number", "date"):
                raise _fail(
                    f"{side.what} is {_KIND.get(side.type, 'a ' + side.type + ' field')}: "
                    "only a number or a date is compared with another field",
                    span,
                )
        if left.type != right.type:
            raise _fail(
                f"{left.what} is {_KIND[left.type]} and {right.what} {_KIND[right.type]}: "
                "compare a number with a number, a date with a date",
                other.span,
            )
        as_text = left.as_text or right.as_text
        return and_(
            left.present,
            right.present,
            _compare(left.compared(as_text), other.op, right.compared(as_text)),
        )

    def _operand(self, key: tuple[str, ...], spans: tuple[Span, ...]) -> _Operand | None:
        """The field ``key`` names, as one side of a comparison with another;
        ``None`` for one part that is no built-in field. Raises ``NameNotFound``
        for a ``class.field`` the workspace does not have."""

        written = ".".join(key)
        if len(key) == 1:
            if KEYS.get(key[0].casefold()) == "name":
                # The name is a field too, as text; never a value's field.
                return _Operand(written, "text", true(), true())
            column = TOP_LEVEL.get(key[0].casefold())
            return None if column is None else _column_operand(written, column)
        resolved = resolve(self.catalog, key[0], key[1], *spans)
        if resolved.column is not None:
            return _column_operand(written, resolved.column)
        assert resolved.found is not None
        found, item = resolved.found
        if item.type not in ("number", "date"):
            return _Operand(written, item.type, true(), true())
        number_field = item.type == "number"
        value = (
            select(ThingFieldValue.number_value if number_field else ThingFieldValue.text_value)
            .where(
                ThingFieldValue.workspace_id == self.workspace_id,
                ThingFieldValue.thing_id == Thing.id,
                ThingFieldValue.field_id == item.id,
            )
            .correlate(Thing)
            .scalar_subquery()
        )
        present = value.is_not(None) if number_field else _non_blank(value)
        return _Operand(
            written,
            item.type,
            value,
            and_(found.carried(self.workspace_id), present),
            as_text=not number_field,
        )

    def asset(self, node: Condition) -> ColumnElement[bool]:
        """``asset:000-123`` (``000123``, ``123``): that asset id, whole;
        ``asset:*`` any, ``!asset`` none."""

        self._ops(node, (":", "=", "!=", "filled", "empty"), "asset")
        if node.op == "filled":
            return Thing.asset_id.is_not(None)
        if node.op == "empty":
            return Thing.asset_id.is_(None)
        assert node.value is not None and node.value_span is not None
        asset_id = parse_asset_id(node.value)
        if asset_id is None:
            raise _fail("An asset id is a number: 000-123, 000123 or 123", node.value_span)
        if node.op == "!=":
            return and_(Thing.asset_id.is_not(None), Thing.asset_id != asset_id)
        # A Thing without one is not that one, under ``-`` too.
        return func.coalesce(Thing.asset_id, 0) == asset_id

    def total(self, node: Condition) -> ColumnElement[bool]:
        """``total(price)>2000``: what the Thing and everything inside it add
        up to (``totals.py``), compared as a number; ``:*`` something to add
        up, ``!`` nothing."""

        total = resolve_total(self.catalog, node.key, node.key_spans, node.summed)
        written = node.written
        if node.op == "any":
            return true()
        if total.what == "quantity":
            # Every Thing has a quantity: there is always something to add up.
            self._ops(node, (":", "=", "!=", "<", "<=", ">", ">="), written)
        if node.op in ("filled", "empty"):
            sums = self.totals.sums(total)
            found = Thing.id.in_(select(sums.c.root_id))
            return found if node.op == "filled" else not_(found)
        op, text, span = compared(node)
        ends = ranged(node)
        unit = total.found[1].unit if total.found else None
        currencies: list[tuple[str, Span]] = []

        def amount(text: str, span: Span) -> ColumnElement[Decimal]:
            if total.what == "price":
                text, span, currency, at = _with_currency(text, span)
                if currency is not None and at is not None:
                    if not self.known(currency):
                        raise _fail("Unknown currency", at)
                    currencies.append((currency, at))
            given = number(text, unit)
            if given is None:
                raise _fail(f"{written} is a number: compare it with a number", span)
            return _number(given)

        if ends is None:
            bounds = [(op, amount(text, span))]
        else:
            (low, low_span), (high, high_span) = ends
            bounds = [(">=", amount(low, low_span)), ("<=", amount(high, high_span))]
        if len({currency for currency, _at in currencies}) > 1:
            raise _fail("A range is in one currency", currencies[-1][1])
        # ``2000eur``: the euro part alone; a plain amount, a total in one currency.
        sums = self.totals.sums(total, currencies[0][0] if currencies else None)
        return Thing.id.in_(
            select(sums.c.root_id).where(
                sums.c.value.is_not(None),
                *(_compare(sums.c.value, way, given) for way, given in bounds),
            )
        )

    def _ops(self, node: Condition, allowed: tuple[str, ...], what: str) -> None:
        if node.op in allowed:
            return
        if node.op == "filled":
            raise _fail(f"{what}:* is not a search: every Thing has one", node.span)
        if node.op == "empty":
            raise _fail(f"!{what} is not a search: every Thing has one", node.span)
        shown = " or ".join(op for op in allowed if op not in ("filled", "empty"))
        raise _fail(f"{what} is compared with {shown}, not {node.op}", node.span)

    def _choices(self, node: Condition) -> list[tuple[str, Span]]:
        """``a|b|c``: each value with its span."""

        assert node.value is not None and node.value_span is not None
        out = []
        at = node.value_span.start
        quoted = node.value_span.end - node.value_span.start != len(node.value)
        if quoted:
            return [(node.value, node.value_span)]
        for part in node.value.split("|"):
            out.append((part, Span(at, at + len(part))))
            at += len(part) + 1
        for part, span in out:
            if not part.strip():
                raise _fail(
                    "Put a value on each side of |", Span(span.start, max(span.end, span.start + 1))
                )
        return out

    def of_class(self, node: Condition) -> ColumnElement[bool]:
        self._ops(node, (":", "=", "filled", "empty"), "class")
        linked = select(ThingClassLink.thing_id).where(
            ThingClassLink.workspace_id == self.workspace_id
        )
        if node.op in ("filled", "empty"):
            has_any = Thing.id.in_(linked)
            return has_any if node.op == "filled" else not_(has_any)
        ids = []
        for name, span in self._choices(node):
            ids.append(self._class(name, span).id)
        return Thing.id.in_(linked.where(ThingClassLink.class_id.in_(ids)))

    def _class(self, name: str, span: Span) -> ClassRef:
        found = self.catalog.find(name)
        if found is None:
            raise _missing(f'There is no class "{name}"', span)
        return found

    def status(self, node: Condition) -> ColumnElement[bool]:
        self._ops(node, (":", "="), "status")
        statuses = []
        for value, span in self._choices(node):
            status = value.strip().casefold()
            if status not in THING_STATUSES:
                raise _fail(f'A status is {", ".join(THING_STATUSES)}, not "{value}"', span)
            statuses.append(status)
        return Thing.status.in_(statuses)

    def tag(self, node: Condition) -> ColumnElement[bool]:
        self._ops(node, (":", "=", "filled", "empty"), "tag")
        tagged = select(ThingTag.thing_id).where(ThingTag.workspace_id == self.workspace_id)
        if node.op in ("filled", "empty"):
            has_any = Thing.id.in_(tagged)
            return has_any if node.op == "filled" else not_(has_any)
        # A tag finds its own Things and those of every tag below it.
        keys = [name_key(value) for value, _span in self._choices(node)]
        return Thing.id.in_(self._tagged(keys))

    def _tagged(self, keys: list[str]):
        self.walks += 1
        return tagged_things(self.workspace_id, keys, f"query_tag_{self.walks}")

    def _named(self, node: Condition, choices: dict[str, str]) -> list[str]:
        """The values of ``key:a|b`` among ``choices`` (value: what it is), in order."""

        self._ops(node, (":", "="), node.key[0].casefold())
        out = []
        for value, span in self._choices(node):
            word = value.strip().casefold()
            if word not in choices:
                shown = " or ".join(choices)
                raise _fail(f'{node.key[0].casefold()}: takes {shown}, not "{value}"', span)
            out.append(word)
        return out

    def kind(self, node: Condition) -> ColumnElement[bool]:
        """``is:place``: the Thing is a place (``-is:place``: it is not);
        ``is:incomplete``: a class it has asks for what it lacks, as the
        dashboard's Needs attention counts it."""

        found = {
            "place": Thing.is_place.is_(True),
            "incomplete": needs_attention_clause(self.workspace_id),
        }
        return or_(*(found[word] for word in self._named(node, {"place": "", "incomplete": ""})))

    def has(self, node: Condition) -> ColumnElement[bool]:
        """``has:photo``: at least one photo; ``has:children``: something
        directly inside it."""

        child = aliased(Thing)
        found = {
            "photo": Thing.id.in_(
                select(ThingFile.thing_id).where(
                    ThingFile.workspace_id == self.workspace_id, ThingFile.role == "photo"
                )
            ),
            "children": Thing.id.in_(
                select(child.parent_id).where(
                    child.workspace_id == self.workspace_id, child.parent_id.is_not(None)
                )
            ),
        }
        return or_(*(found[word] for word in self._named(node, {"photo": "", "children": ""})))

    def maintenance(self, node: Condition) -> ColumnElement[bool]:
        """``maintenance:due``: an open entry due within the next
        ``due_rules.AHEAD_DAYS`` days or overdue; ``maintenance:overdue``: one
        whose day has passed; ``maintenance:*`` any open entry, ``!maintenance``
        none. Today is the reader's day, as for ``today`` in a date."""

        self._ops(node, (":", "=", "filled", "empty"), "maintenance")
        if node.op in ("filled", "empty"):
            planned = due_rules.thing_has_open(self.workspace_id)
            return planned if node.op == "filled" else not_(planned)
        today = self.today
        found = {
            "due": due_rules.thing_has_open(self.workspace_id, due_rules.due_by(today)),
            "overdue": due_rules.thing_has_open(self.workspace_id, due_rules.overdue_on(today)),
        }
        return or_(*(found[word] for word in self._named(node, {"due": "", "overdue": ""})))

    def _named_things(self, node: Condition) -> ColumnElement[bool]:
        """A Thing's name has (``:``) or is (``=``) the term's value."""

        value = name_key(node.value or "")
        if node.op == ":":
            return Thing.name_key.like(like_pattern(value), escape="\\")
        return Thing.name_key == value

    def inside(self, node: Condition) -> ColumnElement[bool]:
        """``in:"Gaming PC"``: anywhere inside a Thing whose name has (``:``)
        or is (``=``) the value, place or not, however deep."""

        if node.op in ("filled", "empty"):
            raise _fail(
                "in takes a name, as in in:rack; for Things inside anything, parent:*", node.span
            )
        self._ops(node, (":", "="), "in")
        return self._below(
            select(Thing.id.label("id")).where(
                Thing.workspace_id == self.workspace_id, self._named_things(node)
            )
        )

    def parent(self, node: Condition) -> ColumnElement[bool]:
        """``parent:rack``: directly inside a Thing whose name has (``:``) or
        is (``=``) the value; ``parent:*`` inside something, ``!parent`` at
        the top level."""

        self._ops(node, (":", "=", "filled", "empty"), "parent")
        if node.op in ("filled", "empty"):
            inside = Thing.parent_id.is_not(None)
            return inside if node.op == "filled" else not_(inside)
        holder = aliased(Thing)
        value = name_key(node.value or "")
        named = (
            holder.name_key.like(like_pattern(value), escape="\\")
            if node.op == ":"
            else holder.name_key == value
        )
        # A Thing at the top level is in no Thing: false, not NULL, under ``-`` too.
        return and_(
            Thing.parent_id.is_not(None),
            Thing.parent_id.in_(
                select(holder.id).where(holder.workspace_id == self.workspace_id, named)
            ),
        )

    def place(self, node: Condition) -> ColumnElement[bool]:
        """Anywhere inside a place whose name has (``:``) or is (``=``) the
        value; ``!place`` at the top level, inside nothing, ``place:*`` inside
        something."""

        self._ops(node, (":", "=", "filled", "empty"), "place")
        if node.op in ("filled", "empty"):
            inside = Thing.parent_id.is_not(None)
            return inside if node.op == "filled" else not_(inside)
        return self._below(
            select(Thing.id.label("id")).where(
                Thing.workspace_id == self.workspace_id,
                Thing.is_place.is_(True),
                self._named_things(node),
            )
        )

    def _below(self, start: Select) -> ColumnElement[bool]:
        """Anywhere below the Things ``start`` selects (``id``), however deep."""

        self.walks += 1
        walk = start.cte(f"query_place_{self.walks}", recursive=True)
        child = aliased(Thing)
        # ``UNION``: a cycle in the table ends the walk (``things.tree``).
        walk = walk.union(
            select(child.id).where(
                child.workspace_id == self.workspace_id,
                child.parent_id == walk.c.id,
            )
        )
        inside = aliased(Thing)
        return Thing.id.in_(
            select(inside.id).where(
                inside.workspace_id == self.workspace_id,
                inside.parent_id.in_(select(walk.c.id)),
            )
        )

    def of_list(self, node: Condition) -> ColumnElement[bool]:
        """``list:"Wish list"``: the Things of the list of that name (any
        case, whole): a static list's items, or what a dynamic list's search
        and filters find now."""

        self._ops(node, (":", "="), "list")
        found = []
        for name, span in self._choices(node):
            the_list = self.catalog.lists.get(name_key(name))
            if the_list is None:
                raise _missing(f'There is no list "{name.strip()}"', span)
            if the_list.problem is not None:
                raise _fail(f'The search of the list "{the_list.name}": {the_list.problem}', span)
            if the_list.node is not None and any(
                isinstance(item, Condition)
                and len(item.key) == 1
                and KEYS.get(item.key[0].casefold()) == "list"
                for item in walk(the_list.node)
            ):
                # Saved before list: was refused there (or imported): no cycles.
                raise _fail(
                    f'The list "{the_list.name}" searches with list:, which a list cannot', span
                )
            found.append(self._list_things(the_list, span))
        return or_(*found)

    def _list_things(self, the_list: ListRef, span: Span) -> ColumnElement[bool]:
        if the_list.static:
            return Thing.id.in_(
                select(ListItem.thing_id).where(
                    ListItem.workspace_id == self.workspace_id, ListItem.list_id == the_list.id
                )
            )
        try:
            # As its own view reads it: a wrong sort: or layout: is wrong here too.
            sort_terms(the_list.node, self.catalog)
            layout_of(the_list.node)
            terms = [true() if the_list.node is None else self.node(the_list.node)]
        except QueryError as error:
            # Its span is in the list's search; the term naming it is what reads wrong here.
            raise _fail(
                f'The search of the list "{the_list.name}": {error.message}', span
            ) from None
        if the_list.place_id is not None:
            terms.append(
                self._below(
                    select(Thing.id.label("id")).where(
                        Thing.workspace_id == self.workspace_id, Thing.id == the_list.place_id
                    )
                )
            )
        if the_list.status is not None:
            terms.append(Thing.status == the_list.status)
        if the_list.tag is not None:
            terms.append(Thing.id.in_(self._tagged([name_key(the_list.tag)])))
        return and_(*terms)

    # -- the built-in fields: columns of the Thing ----------------------------

    def column(self, node: Condition, about: Column, what: str) -> ColumnElement[bool]:
        """``maker:``, ``price>1000``, ``details.model=x``, ``bought:2025``…:
        a column read with the operators its type has."""

        column = getattr(Thing, about.column)
        if about.type in ("text", "currency"):
            self._ops(node, (":", "=", "!=", "filled", "empty"), what)
            if node.op == "filled":
                return _non_blank(column)
            if node.op == "empty":
                return not_(_non_blank(column))
            assert node.value is not None
            if about.type == "currency" and not self.known(node.value.strip().upper()):
                assert node.value_span is not None
                raise _fail("Unknown currency", node.value_span)
            if node.op == "!=":
                return and_(_non_blank(column), not_(_equals(column, node.value)))
            if node.op == ":" and about.type == "text":
                return _contains(column, node.value)
            return _equals(column, node.value)
        if node.op in ("filled", "empty"):
            if about.every:
                self._ops(node, (), what)
            filled = column.is_not(None)
            return filled if node.op == "filled" else not_(filled)
        op, text, span = compared(node)
        ends = ranged(node)
        if about.type == "number":
            currencies: list[tuple[str, Span]] = []

            def amount(text: str, span: Span) -> ColumnElement[Decimal]:
                if about is PRICE:
                    text, span, currency, at = _with_currency(text, span)
                    if currency is not None and at is not None:
                        if not self.known(currency):
                            raise _fail("Unknown currency", at)
                        currencies.append((currency, at))
                given = number(text)
                if given is None:
                    raise _fail(f"{what} is a number: compare it with a number", span)
                return _number(given)

            if ends is None:
                condition = _compare(column, op, amount(text, span))
            else:
                (low, low_span), (high, high_span) = ends
                condition = and_(column >= amount(low, low_span), column <= amount(high, high_span))
            if len({currency for currency, _at in currencies}) > 1:
                raise _fail("A range is in one currency", currencies[-1][1])
            if currencies:
                # ``1000eur``: that currency alone; a plain amount compares in any.
                condition = and_(condition, Thing.currency == currencies[0][0])
            return and_(column.is_not(None), condition)

        return and_(column.is_not(None), self._dated(node, column, what, instant=about.instant))

    def _dated(
        self,
        node: Condition,
        column: ColumnElement,
        what: str,
        *,
        instant: bool = False,
        as_text: bool = False,
    ) -> ColumnElement[bool]:
        """``bought:2025``, ``>2025-06``, ``:-7d``, ``2024..2025``: a date
        (``instant``: a moment, compared by its UTC day) within, before or
        after the days written. ``as_text``: a date field's ``2026-11-29``,
        which compares as text in date order."""

        op, text, span = compared(node)
        ends = ranged(node)

        def days_of(text: str, span: Span) -> tuple[date | datetime, date | datetime]:
            # A moment counts from this one, a date from the reader's day.
            base = self.now if instant else datetime.combine(self.today, time.min, tzinfo=UTC)
            try:
                point = relative_date(text, base)
            except ValueError:
                raise _fail("That is too far off", span) from None
            if point is not None:
                # The moment itself for an instant; its day for a date.
                if instant:
                    return point, point
                return point.date(), point.date() + timedelta(days=1)
            if text.strip().casefold() == TODAY:
                days = (self.today, self.today + timedelta(days=1))
            else:
                days = period(text)
            if days is None:
                raise _fail(
                    f"{what} is a date: write 2025, 2025-06, 2025-06-14, today or -7d", span
                )
            if instant:
                start, end = days
                return (
                    datetime.combine(start, time.min, tzinfo=UTC),
                    datetime.combine(end, time.min, tzinfo=UTC),
                )
            return days

        def bound(day: date | datetime) -> object:
            return day.isoformat() if as_text else day

        if ends is not None:
            (low, low_span), (high, high_span) = ends
            start, end = days_of(low, low_span)[0], days_of(high, high_span)[1]
            return and_(column >= bound(start), column < bound(end))
        if _RELATIVE.fullmatch(text.strip()):
            # ``added:-7d`` is from then on; one moment is no period to equal.
            if op in ("=", "!="):
                raise _fail(RELATIVE_OPS, node.span)
            op = ">=" if op == ":" else op
        start, end = (bound(day) for day in days_of(text, span))
        within = and_(column >= start, column < end)
        return {
            ":": within,
            "=": within,
            "!=": not_(within),
            "<": column < start,
            "<=": column < end,
            ">": column >= end,
            ">=": column >= start,
        }[op]

    # -- class.field -------------------------------------------------------

    def dotted(self, node: Condition) -> ColumnElement[bool]:
        """``class.field``: a class's field, or a built-in class's
        (``details.manufacturer``, ``purchase.price``, one added to them)."""

        class_name, field_name = node.key
        resolved = resolve(self.catalog, class_name, field_name, *node.key_spans)
        if node.op == "any":
            return true()
        if resolved.column is not None:
            return self.column(node, resolved.column, ".".join(node.key))
        assert resolved.found is not None
        found, item = resolved.found
        has_class = found.carried(self.workspace_id)
        if item.type == "item":
            return and_(has_class, self.slot(node, found, item))
        return and_(has_class, self.value(node, found, item))

    def _with_value(self, item: FieldRef, *where: ColumnElement[bool]) -> ColumnElement[bool]:
        return Thing.id.in_(
            select(ThingFieldValue.thing_id).where(
                ThingFieldValue.workspace_id == self.workspace_id,
                ThingFieldValue.field_id == item.id,
                *where,
            )
        )

    def value(self, node: Condition, found: ClassRef, item: FieldRef) -> ColumnElement[bool]:
        what = f"{found.name}.{item.name}"
        filled = (
            ThingFieldValue.number_value.is_not(None)
            if item.type == "number"
            else _non_blank(ThingFieldValue.text_value)
        )
        if node.op == "filled":
            return self._with_value(item, filled)
        if node.op == "empty":
            return not_(self._with_value(item, filled))
        assert node.value is not None and node.value_span is not None
        if item.type == "date":
            return self._with_value(
                item, self._dated(node, ThingFieldValue.text_value, what, as_text=True)
            )
        if item.type == "boolean":
            return self._with_value(item, self._answered(node, what))
        if item.type == "choice":
            return self._with_value(item, *self._chosen(node, item, what))
        if item.type == "number":
            op, text, span = compared(node)
            column = ThingFieldValue.number_value

            def given(text: str, span: Span) -> ColumnElement[Decimal]:
                found = number(text, item.unit)
                if found is None:
                    raise _fail(f"{what} is a number field: compare it with a number", span)
                return _number(found)

            ends = ranged(node)
            if ends is not None:
                (low, low_span), (high, high_span) = ends
                return self._with_value(
                    item,
                    column >= given(low, low_span),
                    column <= given(high, high_span),
                )
            return self._with_value(
                item, column.is_not(None), _compare(column, op, given(text, span))
            )
        if node.op in ("<", "<=", ">", ">="):
            raise _fail(f"{what} is a text field: use : (has) or = (is), not {node.op}", node.span)
        column = ThingFieldValue.text_value
        if node.op == ":":
            return self._with_value(item, _contains(column, node.value))
        if node.op == "=":
            return self._with_value(item, _equals(column, node.value))
        return self._with_value(item, filled, not_(_equals(column, node.value)))

    def _answered(self, node: Condition, what: str) -> ColumnElement[bool]:
        """``field:yes``, ``field=no``, ``field!=yes``: a yes/no field's answer
        (``true``/``false`` read as yes/no too); unanswered is ``!field``."""

        assert node.value is not None and node.value_span is not None
        answer = boolean_text(node.value)
        if node.op not in (":", "=", "!=") or answer is None:
            raise _fail(f"{what} is a yes/no field: write yes or no", node.span)
        if node.op == "!=":
            answer = "false" if answer == "true" else "true"
        return ThingFieldValue.text_value == answer

    def _chosen(
        self, node: Condition, item: FieldRef, what: str
    ) -> tuple[ColumnElement[bool], ...]:
        """``field:rf``, ``field=RF``, ``field!=RF``: one of a choice field's
        options, in any case; one it does not have is refused, naming them."""

        assert node.value is not None and node.value_span is not None
        if node.op not in (":", "=", "!="):
            raise _fail(f"{what} is a choice field: use : or = with one of its options", node.span)
        option = option_of(list(item.options), node.value)
        if option is None:
            raise _fail(f"{what} is one of {', '.join(item.options)}", node.value_span)
        if node.op == "!=":
            return (_non_blank(ThingFieldValue.text_value), ThingFieldValue.text_value != option)
        return (ThingFieldValue.text_value == option,)

    def slot(self, node: Condition, found: ClassRef, item: FieldRef) -> ColumnElement[bool]:
        """A slot is filled by the Things inside that fill it; ``:`` and ``=``
        match one of them by name."""

        child = aliased(Thing)
        filling = select(child.parent_id).where(
            child.workspace_id == self.workspace_id,
            child.slot_field_id == item.id,
            child.parent_id.is_not(None),
        )
        if node.op == "filled":
            return Thing.id.in_(filling)
        if node.op == "empty":
            return not_(Thing.id.in_(filling))
        if node.op not in (":", "="):
            raise _fail(
                f"{found.name}.{item.name} is a slot: use :* (filled), !{node.key[0]}."
                f"{node.key[1]} (empty) or : with a name",
                node.span,
            )
        value = name_key(node.value or "")
        named = (
            child.name_key.like(like_pattern(value), escape="\\")
            if node.op == ":"
            else child.name_key == value
        )
        return Thing.id.in_(filling.where(named))


# A field's type as an error names it.
_KIND = {
    "number": "a number",
    "date": "a date",
    "moment": "a moment (when it happened)",
    "text": "text",
    "url": "a link",
    "currency": "a currency",
    "choice": "a choice field",
    "boolean": "a yes/no field",
    "item": "a slot",
}


@dataclass(frozen=True)
class _Operand:
    """One side of ``quantity<consumable.keep``: what it is as written, its
    type (``number``, ``date`` or another), its value on the Thing and when it
    has one. ``as_text``: a date field's ``2026-11-29``."""

    what: str
    type: str
    value: ColumnElement
    present: ColumnElement[bool]
    as_text: bool = False

    def compared(self, as_text: bool) -> ColumnElement:
        """Its value beside the other side's: a built-in date as ISO text where
        the other is a date field's text, which orders the same."""

        return cast(self.value, String) if as_text and not self.as_text else self.value


def _column_operand(written: str, column: Column) -> _Operand:
    value = getattr(Thing, column.column)
    kind = "moment" if column.instant else column.type
    return _Operand(written, kind, value, value.is_not(None))


def _compare(column: ColumnElement, op: str, given: object) -> ColumnElement[bool]:
    return {
        ":": column == given,
        "=": column == given,
        "!=": column != given,
        "<": column < given,
        "<=": column <= given,
        ">": column > given,
        ">=": column >= given,
    }[op]


def term_key(node: Condition, catalog: Catalog) -> str:
    """What a term is about, the same however it is written: ``maker``,
    ``manufacturer`` and ``details.manufacturer`` are one key (unless the
    workspace's own class Details has a field ``manufacturer``), a class
    field any case with its spaces as ``_``."""

    if node.total:
        try:
            return total_key(resolve_total(catalog, node.key, node.key_spans))
        except QueryError:
            return f"total({'.'.join(ref_key(part) for part in node.key)})"
    if len(node.key) == 2:
        return column_key(catalog, *node.key) or ".".join(ref_key(part) for part in node.key)
    key = node.key[0].casefold()
    return KEYS.get(key, key)


def keys_of(node: Node, catalog: Catalog) -> set[str]:
    """The keys the terms of ``node`` are about, however deep."""

    return {term_key(item, catalog) for item in walk(node) if isinstance(item, Condition)}


def without_overridden(items: tuple[Node, ...], catalog: Catalog) -> list[Node]:
    """Terms side by side, without those a later ``key:any`` lets go of: each
    earlier term about that key alone (``status:wanted status:any`` is
    ``status:any``). A term about other keys too, such as an OR of a status
    and a tag, stays."""

    dropped: set[int] = set()
    for at, item in enumerate(items):
        if isinstance(item, Condition) and item.op == "any":
            key = term_key(item, catalog)
            dropped.update(index for index in range(at) if keys_of(items[index], catalog) == {key})
    return [item for index, item in enumerate(items) if index not in dropped]


def compile_query(
    node: Node | None,
    catalog: Catalog,
    workspace_id: UUID,
    totals: Totals | None = None,
    *,
    today: date | None = None,
) -> ColumnElement[bool]:
    """``node`` as a condition on ``Thing`` within ``workspace_id``; a query
    with no terms matches every Thing. Raises ``QueryError`` for a name the
    workspace does not have or an operator that does not fit. ``totals``: the
    walk its ``total(...)`` terms share with the statement's sorts. ``today``:
    the day ``today`` is and a date's ``-7d`` counts from (the UTC day without one)."""

    if node is None:
        return true()
    # Its sort is read where the Things are ordered, its layout where they
    # show; a wrong one is wrong here too.
    sort_terms(node, catalog)
    layout_of(node)
    return _Compiler(catalog, workspace_id, totals, today).node(node)


__all__ = ["KEYS", "compile_query", "keys_of", "number", "term_key", "without_overridden"]
