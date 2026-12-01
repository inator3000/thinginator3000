"""What an export's lists become in a workspace, once its Things are in.

All of them in one transaction, after the last Thing. A static list's Things
are the ones this import made, or a previous import of the same export (by
their ``import_ref``); one whose Thing is not here (skipped for its asset id)
is left out with a warning. A list with the same name, description and settings
(and, for a static one, the same Things in the same order with the same notes)
is that list; any other gets a new one, under its name or, when a list with
other settings has it, with a number after it (``Wishlist (2)``). So a run that
carries on, or the same export imported again, makes no list twice.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import count
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.imports.own_commit import ClassPlan, numbered
from app.application.imports.own_export import SOURCE, OwnExport, OwnList
from app.application.imports.run_state import ImportJob, RunProgress
from app.application.lists.commands import MAX_LISTS, view_from_search
from app.application.thing_query.catalog import ref_key
from app.application.thing_query.layout import tree_for_rows
from app.application.thing_query.syntax import (
    TOTAL,
    Condition,
    QueryError,
    Span,
    field_named,
    parse,
    summed_name,
    walk,
)
from app.contracts.lists import NAME_MAX_LENGTH, QUERY_MAX_LENGTH
from app.contracts.maintenance import RULES_MAX
from db.models import ListItem, MaintenanceRule, Thing, ThingList, name_key

_CHUNK = 500


def nowhere(export_id: str) -> UUID:
    """The place filter of a list whose place is not here: no Thing has this
    id, so it finds nothing, and the same export gets the same one again."""

    return uuid5(NAMESPACE_URL, f"{SOURCE}:{export_id}:nowhere")


async def _imported_ids(
    db: AsyncSession, workspace_id: UUID, export_id: str, refs: set[str]
) -> dict[str, UUID]:
    """The Things here the export's ``refs`` became."""

    prefix = f"{SOURCE}:{export_id}:"
    wanted = sorted(prefix + ref for ref in refs)
    found: dict[str, UUID] = {}
    for start in range(0, len(wanted), _CHUNK):
        rows = await db.execute(
            select(Thing.import_ref, Thing.id).where(
                Thing.workspace_id == workspace_id,
                Thing.import_ref.in_(wanted[start : start + _CHUNK]),
            )
        )
        found.update({ref.removeprefix(prefix): thing_id for ref, thing_id in rows})
    return found


def _renamed_class(
    class_name: str, field_name: str, renamed: dict[str, str], fields: dict[str, frozenset[str]]
) -> str | None:
    """The name ``class_name.field_name`` gives its class here, if it came under
    another; ``None`` where the path is not the class's (``details.manufacturer``
    is the built-in section's, not a class Details that came as ``Details (2)``)."""

    key = ref_key(class_name)
    own = fields.get(key)
    if own is not None and ref_key(field_name) not in own:
        return None
    return renamed.get(key)


Moved = dict[tuple[str, str], tuple[str, str]]


def _renamed_path(
    path: str | None,
    renamed: dict[str, str],
    fields: dict[str, frozenset[str]],
    moved: Moved | None = None,
) -> str | None:
    """``server.ram`` as ``server_2.ram`` when the class came as ``Server (2)``,
    as ``imported_extras.server_ram`` when the field went to Imported extras;
    ``sum(server.ram)`` as ``sum(server_2.ram)`` (``total(...)`` as ``total(...)``)."""

    total = TOTAL.fullmatch(path or "")
    if total is not None:
        inner = _renamed_path(total.group(1), renamed, fields, moved)
        return f"{summed_name(total)}({inner})"
    if path is None or "." not in path:
        return path
    class_name, _dot, field_name = path.partition(".")
    went = (moved or {}).get((ref_key(class_name), ref_key(field_name)))
    if went is not None:
        return f"{went[0]}.{went[1]}"
    new = _renamed_class(class_name, field_name, renamed, fields)
    return path if new is None else f"{new}.{field_name}"


def _renamed_sort(value: str, *rename) -> str:
    """A ``sort:`` term's value (``sum(server.ram):desc``) with its path renamed."""

    path, colon, direction = value.rpartition(":")
    if not colon or direction.casefold() not in ("asc", "desc"):
        path, colon, direction = value, "", ""
    return f"{_renamed_path(path, *rename)}{colon}{direction}"


def _moved_path(path: str, moved: Moved | None) -> str | None:
    """``server.ram`` (in ``sum(...)`` too) when that field went to Imported extras."""

    total = TOTAL.fullmatch(path)
    if total is not None:
        return _moved_path(total.group(1), moved)
    class_name, dot, field_name = path.partition(".")
    if dot and (ref_key(class_name), ref_key(field_name)) in (moved or {}):
        return f"{ref_key(class_name)}.{ref_key(field_name)}"
    return None


def _path_key(path: str | None) -> tuple[str, str] | None:
    """The class and field ``server.ram`` (in ``sum(...)`` too) names, as keys."""

    total = TOTAL.fullmatch(path or "")
    if total is not None:
        return _path_key(total.group(1))
    class_name, dot, field_name = (path or "").partition(".")
    return (ref_key(class_name), ref_key(field_name)) if dot else None


def _named_paths(spec: OwnList) -> list[tuple[str, str]]:
    """Every class's field the list names: in its search (a term, a sort by
    one), its columns, pins and sort field."""

    named = [_path_key(column) for column in [*spec.columns, *spec.pins, spec.sort_field]]
    named.extend(_search_paths(spec.q))
    return [one for one in dict.fromkeys(named) if one is not None]


def _search_paths(q: str | None) -> list[tuple[str, str] | None]:
    """Every class's field a search names: a term, a sort by one."""

    named: list[tuple[str, str] | None] = []
    try:
        node = parse(q or "")
    except QueryError:
        node = None
    for item in walk(node) if node is not None else ():
        if not isinstance(item, Condition):
            continue
        other = field_named(item)
        if other is not None and len(other.key) == 2:
            named.append((ref_key(other.key[0]), ref_key(other.key[1])))
        if len(item.key) == 2:
            named.append((ref_key(item.key[0]), ref_key(item.key[1])))
        elif item.key[0].casefold() == "sort" and item.value:
            path, colon, direction = item.value.rpartition(":")
            if not colon or direction.casefold() not in ("asc", "desc"):
                path = item.value
            named.append(_path_key(path))
    return named


def _rename_path(
    key: tuple[str, ...],
    spans: tuple[Span, ...],
    renamed: dict[str, str],
    fields: dict[str, frozenset[str]],
    moved: Moved | None,
    changes: list[tuple[Span, str]],
    named: list[str],
) -> None:
    """``server.ram`` written at ``spans``: its class by the name it has here,
    or its path in Imported extras when the field went there (``named``)."""

    went = (moved or {}).get((ref_key(key[0]), ref_key(key[1])))
    if went is not None:
        named.append(f"{ref_key(key[0])}.{ref_key(key[1])}")
        changes.append((spans[0], went[0]))
        changes.append((spans[1], went[1]))
        return
    new = _renamed_class(key[0], key[1], renamed, fields)
    if new is not None:
        changes.append((spans[0], new))


def _renamed_query(
    text: str,
    renamed: dict[str, str],
    fields: dict[str, frozenset[str]],
    moved: Moved | None = None,
) -> tuple[str, bool, list[str]]:
    """The query with each class it names (``class:server``, ``server.ram``,
    a ``sort:`` by one) by the name that class has here, and each field that
    went to Imported extras by its path there; as it was when it cannot be
    read. True when it names such a class or field and stays as it was: too
    long to rename. And the paths it names of fields that went to Imported
    extras (``server.ram``), renamed or not."""

    try:
        node = parse(text)
    except QueryError:
        return text, False, []
    changes: list[tuple[Span, str]] = []
    named: list[str] = []
    for item in walk(node) if node is not None else ():
        if not isinstance(item, Condition):
            continue
        other = field_named(item)
        if other is not None and len(other.key) == 2:
            # ``quantity<consumable.keep``: the field its value names too.
            _rename_path(other.key, other.key_spans, renamed, fields, moved, changes, named)
        if len(item.key) == 2:
            _rename_path(item.key, item.key_spans, renamed, fields, moved, changes, named)
        elif item.key[0].casefold() == "sort" and item.value and item.value_span:
            span = item.value_span
            if span.end - span.start == len(item.value):
                path = item.value.rpartition(":")[0] or item.value
                went_to = _moved_path(path, moved) or _moved_path(item.value, moved)
                if went_to is not None:
                    named.append(went_to)
                sort = _renamed_sort(item.value, renamed, fields, moved)
                if sort != item.value:
                    changes.append((span, sort))
        elif item.key[0].casefold() == "class" and item.value and item.value_span:
            span = item.value_span
            if span.end - span.start != len(item.value):
                # Quoted: one name.
                parts = [(item.value, span.start, span.end)]
            else:
                parts, at = [], span.start
                for part in item.value.split("|"):
                    parts.append((part, at, at + len(part)))
                    at += len(part) + 1
            for part, start, end in parts:
                if ref_key(part) in renamed:
                    changes.append((Span(start, end), renamed[ref_key(part)]))
    out = text
    for span, new in sorted(changes, key=lambda change: change[0].start, reverse=True):
        out = out[: span.start] + new + out[span.end :]
    named = list(dict.fromkeys(named))
    # `` (2)`` makes a name longer: one that no longer fits stays as it was.
    if len(out) > QUERY_MAX_LENGTH:
        return text, True, named
    return out, False, named


def _signature(row, items: tuple) -> tuple:
    return (
        row.kind,
        row.description,
        row.q,
        row.status,
        row.place_id,
        row.tag,
        row.view,
        tuple(row.columns or ()),
        tuple(row.pins or ()),
        row.sort,
        row.sort_field,
        row.direction,
        items,
    )


async def _existing(db: AsyncSession, workspace_id: UUID) -> dict[str, tuple]:
    items: dict[UUID, list] = defaultdict(list)
    rows = await db.execute(
        select(ListItem.list_id, ListItem.thing_id, ListItem.note)
        .where(ListItem.workspace_id == workspace_id)
        .order_by(ListItem.list_id, ListItem.position, ListItem.id)
    )
    for list_id, thing_id, note in rows:
        items[list_id].append((thing_id, note))
    lists = await db.execute(select(ThingList).where(ThingList.workspace_id == workspace_id))
    return {row.name_key: _signature(row, tuple(items.get(row.id, ()))) for row in lists.scalars()}


def _wanted(
    spec: OwnList,
    export_id: str,
    ids: dict[str, UUID],
    renamed: dict[str, str],
    fields: dict[str, frozenset[str]],
    progress: RunProgress,
    moved: Moved | None = None,
    skipped_here: set[tuple[str, str]] | None = None,
):
    """The list as it comes here, and its Things with their notes, in order.
    A class it names that came under another name is named by that one, and
    a field that went to Imported extras by its path there."""

    row = ThingList(kind=spec.kind, name=spec.name, description=spec.description)
    for key in ("status", "tag", "view", "sort", "direction"):
        setattr(row, key, getattr(spec, key))
    # An export from before layout:tree says the tree as layout:rows.
    q = tree_for_rows(spec.q)

    def paths(*kept):
        """The list's columns, pins and sort field as ``kept`` renames them."""

        return (
            [_renamed_path(column, *kept) for column in spec.columns],
            [_renamed_path(column, *kept) for column in spec.pins],
            _renamed_path(spec.sort_field, *kept),
        )

    class_q, class_too_long, _named = _renamed_query(q, renamed, fields)
    class_columns, _pins, class_sort = paths(renamed, fields)
    all_q, all_too_long, moved_named = _renamed_query(q, renamed, fields, moved)
    row.columns, row.pins, row.sort_field = paths(renamed, fields, moved)
    # Too long once the moved fields are named there: the classes' new names
    # alone, when they fit, else the search as it was.
    row.q = class_q if all_too_long else all_q
    view_from_search(row)
    if class_too_long and all_too_long:
        progress.warn(
            "list_class_renamed",
            f"{spec.name}: its search names a class that came under another name, "
            "and is too long to rename: it may find this workspace's own class",
        )
    elif (class_q, class_columns, class_sort) != (q, spec.columns, spec.sort_field):
        progress.warn(
            "list_class_renamed",
            f"{spec.name}: a class it names came under another name, and it names that one",
        )
    if all_too_long and moved_named:
        progress.warn(
            "list_field_moved",
            f"{spec.name}: its search names {', '.join(moved_named)}, which went to Imported "
            "extras, and is too long to name it there: it finds this workspace's own field "
            "of that name",
        )
    elif (row.q, row.columns, row.sort_field) != (class_q, class_columns, class_sort):
        progress.warn(
            "list_field_moved",
            f"{spec.name}: a field it names went to Imported extras, and it names it there",
        )
    # A field left out whose path the class here has for one of another kind:
    # the list finds this workspace's field now, not the export's.
    left = [f"{one[0]}.{one[1]}" for one in _named_paths(spec) if one in (skipped_here or set())]
    if left:
        progress.warn(
            "list_field_skipped",
            f"{spec.name}: it names {', '.join(left)}, which was left out: it finds this "
            "workspace's own field of that name",
        )
    row.place_id = None
    if spec.place_ref is not None or spec.place_gone:
        row.place_id = ids.get(spec.place_ref) if spec.place_ref else None
        if row.place_id is None:
            row.place_id = nowhere(export_id)
            if spec.place_ref is not None:
                progress.warn(
                    "list_place_missing",
                    f"{spec.name}: its place was not imported, so it finds nothing",
                )
    items = tuple((ids[item.thing_ref], item.note) for item in spec.items if item.thing_ref in ids)
    if len(items) < len(spec.items):
        progress.warn(
            "list_item_missing",
            f"{spec.name}: {len(spec.items) - len(items)} of its things were not imported, "
            "left out of it",
        )
    return row, items


async def add_lists(
    db: AsyncSession, job: ImportJob, export: OwnExport, progress: RunProgress, plan: ClassPlan
) -> None:
    """Find or make the export's lists. The caller holds the lease and commits."""

    if not export.lists:
        return
    workspace_id = job.workspace_id
    refs = {item.thing_ref for spec in export.lists for item in spec.items}
    refs |= {spec.place_ref for spec in export.lists if spec.place_ref}
    ids = await _imported_ids(db, workspace_id, export.export_id, refs)
    taken = await _existing(db, workspace_id)
    result = progress.result
    created = handled = 0
    for spec in export.lists:
        row, items = _wanted(
            spec,
            export.export_id,
            ids,
            plan.renamed,
            plan.renamed_fields,
            progress,
            plan.moved,
            plan.skipped_here,
        )
        wanted = _signature(row, items)
        for attempt in count(1):
            name = numbered(spec.name, attempt, NAME_MAX_LENGTH)
            found = taken.get(name_key(name))
            if found is None or found == wanted:
                break
        handled += 1
        if found is not None:
            continue
        if len(taken) >= MAX_LISTS:
            handled -= 1
            progress.warn("list_limit", f"{spec.name}: not made, a workspace holds {MAX_LISTS}")
            continue
        row.workspace_id = workspace_id
        row.name = name
        db.add(row)
        await db.flush()
        db.add_all(
            ListItem(
                workspace_id=workspace_id,
                list_id=row.id,
                thing_id=thing_id,
                position=position,
                note=note,
            )
            for position, (thing_id, note) in enumerate(items)
        )
        await db.flush()
        taken[name_key(name)] = wanted
        created += 1
    result["lists_created"] = result.get("lists_created", 0) + created
    # A run that carries on finds the lists it made: still made by this import.
    result["lists_matched"] = max(handled - result["lists_created"], 0)


def _rule_query(name: str, q: str, plan: ClassPlan, progress: RunProgress) -> str:
    """The rule's search naming its classes and fields as they came here, as
    a list's does (``add_lists``), and what the import says of it."""

    class_q, class_too_long, _named = _renamed_query(q, plan.renamed, plan.renamed_fields)
    all_q, all_too_long, moved_named = _renamed_query(
        q, plan.renamed, plan.renamed_fields, plan.moved
    )
    # Too long once the moved fields are named there: the classes' new names
    # alone, when they fit, else the search as it was.
    found = class_q if all_too_long else all_q
    if class_too_long and all_too_long:
        progress.warn(
            "rule_class_renamed",
            f"{name}: its search names a class that came under another name, "
            "and is too long to rename: it may find this workspace's own class",
        )
    elif class_q != q:
        progress.warn(
            "rule_class_renamed",
            f"{name}: a class it names came under another name, and it names that one",
        )
    if all_too_long and moved_named:
        progress.warn(
            "rule_field_moved",
            f"{name}: its search names {', '.join(moved_named)}, which went to Imported "
            "extras, and is too long to name it there: it finds this workspace's own field "
            "of that name",
        )
    elif found != class_q:
        progress.warn(
            "rule_field_moved",
            f"{name}: a field it names went to Imported extras, and it names it there",
        )
    # A field left out whose path the class here has for one of another kind:
    # the rule finds this workspace's field now, not the export's.
    skipped = plan.skipped_here or set()
    left = [f"{one[0]}.{one[1]}" for one in dict.fromkeys(_search_paths(q)) if one in skipped]
    if left:
        progress.warn(
            "rule_field_skipped",
            f"{name}: it names {', '.join(left)}, which was left out: it finds this "
            "workspace's own field of that name",
        )
    return found


async def add_rules(
    db: AsyncSession, job: ImportJob, export: OwnExport, progress: RunProgress, plan: ClassPlan
) -> None:
    """Find or make the export's maintenance rules, each search naming its
    classes as they came here (``Server (2)``). A rule of the same name and
    search is that rule, so a run that carries on, or the same export again,
    makes none twice. The caller holds the lease and commits."""

    if not export.rules:
        return
    workspace_id = job.workspace_id
    rows = await db.execute(
        select(MaintenanceRule.name, MaintenanceRule.q).where(
            MaintenanceRule.workspace_id == workspace_id
        )
    )
    taken = {(name, q) for name, q in rows}
    held = len(taken)
    result = progress.result
    created = matched = 0
    for spec in export.rules:
        q = _rule_query(spec.name, spec.q, plan, progress)
        if (spec.name, q) in taken:
            matched += 1
            continue
        if held >= RULES_MAX:
            progress.warn(
                "rule_limit", f"{spec.name}: not made, a workspace holds {RULES_MAX} rules"
            )
            continue
        db.add(MaintenanceRule(workspace_id=workspace_id, name=spec.name, q=q, muted=spec.muted))
        taken.add((spec.name, q))
        held += 1
        created += 1
    await db.flush()
    result["rules_created"] = result.get("rules_created", 0) + created
    # A run that carries on finds the rules it made: still made by this import.
    result["rules_matched"] = max(created + matched - result["rules_created"], 0)
