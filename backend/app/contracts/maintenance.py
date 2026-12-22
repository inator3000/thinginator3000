"""Request and response schemas of a Thing's maintenance entries and the
series that repeat them."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from inator_backend_kit import (
    BoundedDate,
    StrictRequestModel,
    StrictResponseModel,
    bounded_string,
)
from pydantic import Field, field_validator, model_validator

from app.contracts.things import CurrencyCode, OptionalNotes, Price, ThingName, ThingSummaryOut

# Entries one Thing holds, the occurrences its series planned included; an
# import (Homebox or Thinginator export) keeps the first ones.
MAINTENANCE_MAX = 500
# Repeating series one Thing holds.
MAINTENANCE_SERIES_MAX = 50

RepeatUnit = Literal["day", "week", "month", "year"]
# ``done``: the next one is ``every`` units after the day it was done.
# ``calendar``: the next slot of the series' own calendar, counted from its
# first day, after the day it was planned for or done (whichever is later).
RepeatAnchor = Literal["done", "calendar"]
RepeatEvery = Annotated[int, Field(ge=1, le=999)]
MaintenanceState = Literal["planned", "done", "skipped"]


class RepeatIn(StrictRequestModel):
    every: RepeatEvery
    unit: RepeatUnit
    anchor: RepeatAnchor = "done"


class _MaintenanceFields(StrictRequestModel):
    notes: OptionalNotes = None
    # A cost without a currency is in the workspace's default currency.
    cost: Price | None = None
    currency: CurrencyCode | None = None
    scheduled_on: BoundedDate | None = None
    # Empty: planned. A day: done on that day.
    done_on: BoundedDate | None = None


class MaintenanceIn(_MaintenanceFields):
    title: ThingName
    # Repeats it: the entry is a new series' first occurrence (a done one
    # plans the next right away). Its title, notes and cost are the template.
    repeat: RepeatIn | None = None

    @model_validator(mode="after")
    def _a_calendar_counts_from_a_day(self) -> MaintenanceIn:
        if (
            self.repeat is not None
            and self.repeat.anchor == "calendar"
            and self.scheduled_on is None
            and self.done_on is None
        ):
            raise ValueError("a repeat on the calendar needs a planned or a done day")
        return self


class MaintenancePatch(_MaintenanceFields):
    """Only the fields sent change; ``null`` clears an optional one (a cleared
    ``done_on`` makes the entry planned again). This entry only: a series'
    rule and template change through its own route.

    A ``done_on`` given to a series' open occurrence marks it done, as
    ``POST …/done`` does, and plans the next one."""

    title: ThingName | None = None

    @field_validator("title")
    @classmethod
    def _title_is_not_cleared(cls, value: object) -> object:
        if value is None:
            raise ValueError("cannot be null")
        return value


class MaintenanceDoneIn(StrictRequestModel):
    """Marks an open entry done that day. A cost or notes sent replace the
    entry's own (planned from its series' template); left out, they stay."""

    done_on: BoundedDate
    notes: OptionalNotes = None
    cost: Price | None = None
    currency: CurrencyCode | None = None


class MaintenanceSkipIn(StrictRequestModel):
    """Skips a series' open occurrence on that day and plans the next one."""

    on: BoundedDate


class MaintenanceSeriesPatch(StrictRequestModel):
    """The series' rule and template. Only the fields sent change; the title
    and notes reach its open occurrence too, the rule the next one it plans.

    ``next_on`` plans the open occurrence of a series that has none (its open
    one was deleted) on that day, from the template; a series with an open
    occurrence answers 409 ``maintenance.series_open_exists``."""

    title: ThingName | None = None
    notes: OptionalNotes = None
    cost: Price | None = None
    currency: CurrencyCode | None = None
    every: RepeatEvery | None = None
    unit: RepeatUnit | None = None
    anchor: RepeatAnchor | None = None
    next_on: BoundedDate | None = None

    @field_validator("title", "every", "unit", "anchor", "next_on")
    @classmethod
    def _not_cleared(cls, value: object) -> object:
        if value is None:
            raise ValueError("cannot be null")
        return value


class MaintenanceOut(StrictResponseModel):
    id: UUID
    thing_id: UUID
    title: str
    notes: str | None
    cost: Decimal | None
    currency: str | None
    scheduled_on: date | None
    done_on: date | None
    # A series' occurrence skipped that day.
    skipped_on: date | None
    state: MaintenanceState
    # The series it is an occurrence of; a one-off has none.
    series_id: UUID | None
    created_at: datetime
    updated_at: datetime


class MaintenanceSeriesOut(StrictResponseModel):
    id: UUID
    thing_id: UUID
    title: str
    notes: str | None
    cost: Decimal | None
    currency: str | None
    every: int
    unit: RepeatUnit
    anchor: RepeatAnchor
    # Its first occurrence's day: where a calendar series counts from.
    starts_on: date
    # Its occurrence nobody has done or skipped yet. None: its open one was
    # deleted; Mark done plans no next until ``next_on`` plans one (or a done
    # one is un-done).
    open_id: UUID | None
    created_at: datetime
    updated_at: datetime


class MaintenanceSpentOut(StrictResponseModel):
    currency: str
    total: Decimal
    # Done entries with a cost in this currency.
    entries: int


class MaintenanceListOut(StrictResponseModel):
    # Planned entries first, the soonest day first (undated ones after them);
    # then the done and skipped ones, the latest first.
    items: list[MaintenanceOut]
    # The Thing's repeating series, the oldest first.
    series: list[MaintenanceSeriesOut]
    # What the done entries cost, one total per currency, the workspace's
    # default first: never converted, never part of what the Things cost.
    spent: list[MaintenanceSpentOut]
    # Entries one Thing can hold.
    limit: int
    # Series one Thing can hold.
    series_limit: int


class MaintenanceDoneOut(StrictResponseModel):
    done: MaintenanceOut
    # The series' next occurrence it planned; a one-off plans none.
    next: MaintenanceOut | None


class MaintenanceSkippedOut(StrictResponseModel):
    skipped: MaintenanceOut
    next: MaintenanceOut | None


class MaintenanceDeletedOut(StrictResponseModel):
    ok: bool


class WorkspaceMaintenanceOut(MaintenanceOut):
    """An entry on the workspace's `/maintenance` page, with its Thing."""

    thing: ThingSummaryOut
    # Upcoming only: days until ``scheduled_on``; below zero, overdue by that many.
    days_left: int | None
    # Its series' rule, for Mark done's "Next:"; null for a one-off.
    series: MaintenanceSeriesOut | None


class MaintenanceScheduledOut(StrictResponseModel):
    """Upcoming's counts, over every page."""

    # The open entries the filters and the search keep.
    matching: int
    # Of those, planned before the reader's day.
    overdue: int
    # Every open entry, whatever the filters.
    total: int


class WorkspaceMaintenancePageOut(StrictResponseModel):
    items: list[WorkspaceMaintenanceOut]
    next_cursor: str | None
    has_more: bool
    # History's first page: what the whole filtered history cost, per currency.
    spent: list[MaintenanceSpentOut] | None
    # Upcoming's first page: how many entries it lists, and of how many.
    scheduled: MaintenanceScheduledOut | None


class MaintenanceSummaryOut(StrictResponseModel):
    # Open entries of owned Things planned before ``today``.
    overdue: int
    # Planned from ``today`` to a week after it.
    due_soon: int
    # The Things the unmuted rules find now (less each rule's snoozed and
    # ignored), each once however many rules find it, and not one counted in
    # ``overdue`` already. The nav's badge is ``overdue``, this and
    # ``rules_unreadable``.
    rule_things: int
    # The unmuted rules whose search no longer reads (its class was deleted):
    # they find nothing until they are mended.
    rules_unreadable: int
    # The reader's day these count from.
    today: date


class MaintenanceDigestIn(StrictRequestModel):
    """The account's daily maintenance digest over Web Push."""

    enabled: bool
    # The local time it comes at, on the account's Preferences zone's clock.
    send_at: time

    @field_validator("send_at")
    @classmethod
    def _whole_minutes(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("a local time, without an offset")
        return value.replace(second=0, microsecond=0)


class MaintenanceDigestOut(StrictResponseModel):
    enabled: bool
    send_at: time
    # The zone ``send_at`` is on: the account's Preferences zone (chosen, else
    # its browser's, else Kyiv). Read-only: Preferences changes it.
    time_zone: str
    # Whether this server sends Web Push at all (its VAPID keys are set).
    push_available: bool


# -- maintenance rules ------------------------------------------------------

# Rules one workspace holds.
RULES_MAX = 50
# Things a rule's list shows at most; the Things page shows them all.
RULE_THINGS_MAX = 200
RULE_QUERY_MAX_LENGTH = 500
RULE_NAME_MAX_LENGTH = 80

RuleName = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=RULE_NAME_MAX_LENGTH, strip_whitespace=True, single_line=True
    ),
]
RuleQuery = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=RULE_QUERY_MAX_LENGTH, strip_whitespace=True, single_line=True
    ),
]
# ``matching``: what the search finds, less the snoozed and ignored;
# ``snoozed``: the Things snoozed until a later day; ``ignored``: the ignored ones.
RuleShow = Literal["matching", "snoozed", "ignored"]


class MaintenanceRuleIn(StrictRequestModel):
    """A rule: a name and a search, as the Things page reads it
    (``class:SIM sim.expiry<+60d``)."""

    name: RuleName
    q: RuleQuery
    # Muted: its Things show under it, but it tells no one (no notification,
    # no digest count, not in the nav's badge).
    muted: bool = False


class MaintenanceRulePatch(StrictRequestModel):
    name: RuleName | None = None
    q: RuleQuery | None = None
    muted: bool | None = None


class QueryProblemOut(StrictResponseModel):
    """Why a saved search no longer reads (a class deleted): the message and
    the span of ``q`` it is about, in Unicode code points, end exclusive."""

    message: str
    start: int
    end: int


class MaintenanceRuleOut(StrictResponseModel):
    id: UUID
    name: str
    q: str
    # Tells no one: no notification, no digest count, not in the nav's badge.
    muted: bool
    # The date the search compares (``sim.expiry`` of ``sim.expiry<+60d``),
    # each Thing's due day; null when it compares none.
    due_key: str | None
    # That date's name on the page ("Expiry", "Warranty until").
    due_name: str | None
    # What the search finds now, less the snoozed and ignored.
    matching: int
    # Of those, the ones whose due day has passed.
    overdue: int
    # Snoozed until a later day, and ignored.
    snoozed: int
    ignored: int
    # Set when the search no longer reads: it finds nothing until changed.
    problem: QueryProblemOut | None
    created_at: datetime
    updated_at: datetime


class MaintenanceRulesOut(StrictResponseModel):
    items: list[MaintenanceRuleOut]
    # The reader's day ``overdue`` counts from.
    today: date


class MaintenanceRuleThingOut(StrictResponseModel):
    thing: ThingSummaryOut
    # The Thing's value of the date the search compares, null without one;
    # today for each Thing a search comparing no date finds.
    due_on: date | None
    overdue: bool
    # The first day the search finds the Thing when its bound counts from
    # today (``expiry<+80d``: 79 days before ``due_on``), the day to act on
    # it; before today, that many days late. Today for a search comparing no
    # date; null for a written bound (``warranty<2027``) or a date only under
    # an ``OR`` (``expiry<+5d OR expiry<+30d``: either side may be why).
    act_on: date | None
    # Hidden before this day; null when not snoozed.
    snoozed_until: date | None
    ignored: bool


class MaintenanceRuleThingsOut(StrictResponseModel):
    items: list[MaintenanceRuleThingOut]
    # How many there are; ``items`` holds the first RULE_THINGS_MAX.
    total: int
    today: date


class MaintenanceRuleThingIn(StrictRequestModel):
    """A Thing under a rule: snoozed until a day (null: not snoozed), ignored
    or not. Neither: as the search finds it."""

    snoozed_until: BoundedDate | None = None
    ignored: bool = False


class MaintenanceRuleThingStateOut(StrictResponseModel):
    rule_id: UUID
    thing_id: UUID
    snoozed_until: date | None
    ignored: bool
