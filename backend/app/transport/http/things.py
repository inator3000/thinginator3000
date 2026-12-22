"""Routes of Things themselves: list, create, read, edit, move and delete, and their history."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from inator_backend_kit.context import OperationContext
from inator_backend_kit.dependency_error_responses import cursor_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.things import (
    asset_ids,
    bulk,
    bulk_edit,
    bulk_search,
    commands,
    duplicate,
    history_feed,
    queries,
    shops,
    tags,
)
from app.contracts.asset_ids import MAX_ASSET_ID
from app.contracts.bulk import (
    BulkOut,
    BulkSearchOut,
    ThingBulkIn,
    ThingSearchBulkIn,
    ThingsInsideBySearchIn,
    ThingsInsideIn,
    ThingsInsideOut,
)
from app.contracts.bulk_edit import BulkEditOut, BulkEditUndoOut, ThingBulkEditIn
from app.contracts.history import HistoryKind, ThingEventPageOut
from app.contracts.query_text import QueryText
from app.contracts.tags import TagCreate, TagDeletedOut, TagOut, TagPatch
from app.contracts.things import (
    BlanksPrintedIn,
    ChildrenPolicy,
    FreeAssetIdsOut,
    NextAssetIdOut,
    ShopSuggestionOut,
    SortDirection,
    ThingChildrenOut,
    ThingDeletedOut,
    ThingIn,
    ThingMoveIn,
    ThingOut,
    ThingPageOut,
    ThingPatch,
    ThingSort,
    ThingStatus,
)
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileStore
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["things"])


@router.get(
    "/things",
    response_model=ThingPageOut,
    responses=cursor_error_responses(
        error_responses(
            errors.FILTER_CONFLICT,
            errors.QUERY_INVALID,
            errors.SORT_FIELD_INVALID,
            errors.FIELDS_INVALID,
        )
    ),
)
async def list_things(
    q: Annotated[
        QueryText | None,
        Query(
            max_length=2000,
            description=(
                "A search query (docs/reference/query-language.md). Plain words each match the name, "
                "manufacturer, model, serial number, asset id (000-001, 000001 or 1) or a "
                "class field's value; keys narrow it: class:server, status:owned|wanted, "
                'tag:x, place:garage, has:children, name:"rack 2", server.motherboard:asus, '
                "gpu.vram>=12, !server.motherboard (empty), server.gpu:* (filled). "
                "Space is AND, OR binds tighter, parentheses group, a leading - negates. "
                "At most 500 characters; an unreadable query answers 422 "
                "thing.query_invalid with the span (start, end) it is about"
            ),
        ),
    ] = None,
    parent_id: UUID | None = Query(
        default=None, description="Only the Things directly inside this one"
    ),
    top_level: bool = Query(default=False, description="Only the Things inside nothing"),
    within: UUID | None = Query(
        default=None, description="Only the Things anywhere inside this one"
    ),
    status: list[ThingStatus] | None = Query(
        default=None, description="Only the Things of these statuses (repeat for several)"
    ),
    tag: Annotated[QueryText | None, Query(max_length=64)] = None,
    class_id: UUID | None = Query(default=None, description="Only the Things of this class"),
    slotted: bool | None = Query(
        default=None,
        description="true: only Things filling a slot of their parent; false: only the others",
    ),
    sort: ThingSort = Query(
        default=ThingSort.NAME,
        description=(
            "price: the Thing's total (price times quantity), compared as a number "
            "whatever the currency; Things without a price come last in both directions. "
            "status, quantity, maker, model, serial, bought, class (the first applied), "
            "place (the Thing it is directly in) and field (sort_field's value: a "
            "number field as a number, a text field in any case): Things without "
            "the value last in both directions, equal ones by name"
        ),
    ),
    direction: SortDirection | None = Query(
        default=None,
        description=("Left out: name and the column sorts ascending, added and price descending"),
    ),
    sort_field: str | None = Query(
        default=None,
        max_length=401,
        description=(
            "With sort=field, the class field it sorts by, as the query language "
            "names it (server.ram). One the workspace has no field for, or a slot, "
            "sorts every Thing as lacking it: by name"
        ),
    ),
    fields: list[str] | None = Query(
        default=None,
        description=(
            "Class fields whose values each item carries in fields, by the path "
            "given (repeat for several, at most 40): fields=server.ram&fields=server.cpu. "
            "A sum (sum(price), sum(qty), sum(server.ram); total(...) is the same) is "
            "what the Thing and "
            "everything inside it add up to, as text: 1760.00 EUR, each currency apart "
            "(107.00 EUR + 30.00 USD), a number without trailing zeros; null with "
            "nothing to add up"
        ),
    ),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=2048),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.list_things(
        q=q,
        parent_id=parent_id,
        top_level=top_level,
        within=within,
        status=status,
        tag=tag,
        class_id=class_id,
        slotted=slotted,
        sort=sort,
        direction=direction,
        sort_field=sort_field,
        fields=fields,
        limit=limit,
        cursor=cursor,
        workspace=workspace,
        db=db,
    )


@router.post(
    "/things",
    response_model=ThingOut,
    status_code=201,
    responses=error_responses(
        errors.PARENT_NOT_FOUND,
        errors.ASSET_ID_TAKEN,
        errors.CLASS_NOT_FOUND,
        errors.SLOT_NOT_IN_CLASS,
        errors.SLOT_FULL,
        errors.FIELD_NOT_APPLICABLE,
        errors.INVALID_NUMBER,
        errors.INVALID_URL,
        errors.INVALID_FIELD_VALUE,
    ),
)
async def create_thing(
    payload: ThingIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.create_thing(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.post(
    "/things:bulk",
    response_model=BulkOut,
    responses=error_responses(errors.PARENT_NOT_FOUND, errors.CLASS_NOT_FOUND),
)
async def bulk_things(
    payload: ThingBulkIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """One action over up to 200 Things: ``move`` (into ``parent_id``, null for
    the top level; a parent the workspace does not have fails the whole
    request, 404 thing.parent_not_found), ``status``, ``delete`` (with
    ``children`` for those that hold others) or ``class`` (one more class,
    ``class_id``: a class the workspace does not have fails the whole
    request, 404 class.not_found; a Thing that carries it already is
    ``unchanged``). Each Thing as its single route
    would do it, in its own transaction: one that fails (thing.move_cycle,
    thing.has_children, thing.not_found, …) fails alone, with that route's
    code and message, and the others stay done. Results come in the order the
    ids were named."""

    return await bulk.run(
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        store=store,
    )


@router.post(
    "/things:inside",
    response_model=ThingsInsideOut,
    responses=error_responses(errors.BULK_TOO_MANY, errors.QUERY_INVALID, errors.FILTER_CONFLICT),
)
async def count_inside(
    payload: ThingsInsideIn | ThingsInsideBySearchIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """How many Things inside those named (at any depth, not named themselves)
    are not ``status`` yet: what "Also mark the N things inside" counts before
    ``PATCH /things/{id}`` with ``status_inside`` or a bulk status with
    ``inside``. A POST, as a status change is asked by those who may make it
    (owners and editors); an id the workspace does not have holds nothing.
    With ``search`` (and ``exclude_ids``) instead of ``ids``: the Things that
    search finds, as ``POST /things:bulk-search`` takes them."""

    return ThingsInsideOut(count=await bulk_search.count_inside(payload, workspace, db))


@router.post(
    "/things:bulk-search",
    response_model=BulkSearchOut,
    responses=error_responses(
        errors.PARENT_NOT_FOUND,
        errors.CLASS_NOT_FOUND,
        errors.BULK_COUNT_CHANGED,
        errors.BULK_TOO_MANY,
        errors.BULK_LEFT_OUT_INSIDE,
        errors.QUERY_INVALID,
        errors.FILTER_CONFLICT,
        errors.MOVE_CYCLE,
        errors.HAS_CHILDREN,
    ),
)
async def bulk_things_by_search(
    payload: ThingSearchBulkIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """One action over every Thing a search finds ("Select all 312"), all
    together: ``search`` as ``GET /things`` takes it, less ``exclude_ids``,
    ``count`` of them as the page said. The search is found again as the
    action is applied; another count changes nothing (409
    thing.bulk_count_changed, ``params.count`` the count now). ``move``,
    ``status``, ``delete`` (``children`` for those that hold others) and
    ``class`` as ``POST /things:bulk`` does each Thing, but in one
    transaction: a Thing refused (thing.move_cycle, thing.has_children, …)
    fails the action whole with that code, the Thing's name before its
    message, and nothing is changed. At most 5000 (400 thing.bulk_too_many)."""

    return await bulk_search.run(
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        store=store,
    )


@router.post(
    "/things:bulk-edit",
    response_model=BulkEditOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.BULK_COUNT_CHANGED,
        errors.BULK_TOO_MANY,
        errors.BULK_EDIT_NAME_INVALID,
        errors.BULK_EDIT_TAGS_TOO_MANY,
        errors.FIELD_NOT_APPLICABLE,
        errors.QUERY_INVALID,
        errors.FILTER_CONFLICT,
    ),
)
async def bulk_edit_things(
    payload: ThingBulkEditIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Edit N things: one form over the Things picked (``ids``, at most 5000,
    in the page's order) or every Thing a search finds (``search`` less
    ``exclude_ids``, by name; ``count`` as the page said, 409
    thing.bulk_count_changed with the count now). Whatever the edit does not
    name is kept as each Thing has it.

    ``dry_run``: what the selection holds (``summary``: each field's one value
    or mixed, the tags with how many carry each, the classes all of them
    carry) and what the edit would do (``rows``, was → will be, and
    ``conflicts``: the Things it cannot be applied to, each with the code its
    single edit answers); nothing is written. Applied: all of them in one
    transaction, each with its own History entries as ``PATCH /things/{id}``
    writes them, or none: a conflict fails it whole with that code, the
    Thing's name before its message. The answer's ``edit_id`` undoes it
    (``POST /things:bulk-edit/{edit_id}/undo``)."""

    return await bulk_edit.run(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.post(
    "/things:bulk-edit/{edit_id}/undo",
    response_model=BulkEditUndoOut,
    responses=error_responses(
        errors.BULK_EDIT_NOT_FOUND,
        errors.BULK_EDIT_UNDONE,
        errors.BULK_EDIT_TOO_OLD,
        errors.BULK_EDIT_CHANGED,
    ),
)
async def undo_bulk_edit(
    edit_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Every Thing of an Edit N things back as it was before it, in one
    transaction, each with its History entries; a Thing deleted since stays
    deleted (``gone``). Once: again answers 409 thing.bulk_edit_undone; more
    than 24 hours after the edit, 409 thing.bulk_edit_too_old. A Thing changed
    again since changes nothing and answers 409 thing.bulk_edit_changed with
    its name: undo that one by hand."""

    return await bulk_edit.undo(
        edit_id=edit_id, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.get(
    "/things/children",
    response_model=ThingChildrenOut,
    responses=error_responses(errors.CHILDREN_TOO_MANY),
)
async def list_children(
    parent_id: list[UUID] = Query(
        min_length=1,
        max_length=queries.MAX_PARENTS,
        description=(
            "The Things whose contents to list (repeat for several, at most "
            f"{queries.MAX_PARENTS}; more answers 422)"
        ),
    ),
    q: Annotated[
        QueryText | None,
        Query(
            max_length=2000,
            description=(
                "A search query, as GET /things reads it: its sort: terms order each "
                "parent's contents (sort:price:desc), else by name; its other terms "
                "narrow them"
            ),
        ),
    ] = None,
    status: list[ThingStatus] | None = Query(
        default=None, description="Only the Things of these statuses (repeat for several)"
    ),
    slotted: bool | None = Query(
        default=None,
        description="true: only Things filling a slot of their parent; false: only the others",
    ),
    limit: int = Query(
        default=queries.MAX_CHILDREN // queries.MAX_PARENTS,
        ge=1,
        le=200,
        description=(
            "At most this many per parent; times the parents named at most "
            f"{queries.MAX_CHILDREN} (422 thing.children_too_many)"
        ),
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """What several Things directly hold, in one request: for each parent the
    first page ``GET /things?parent_id=…&sort=name&direction=asc`` with the
    same ``q``, ``status``, ``slotted`` and ``limit`` answers, its
    ``next_cursor`` one that request goes on from. The default ``limit`` lets the most
    parents come at once. A parent named twice comes once; one the
    workspace does not have holds nothing, as there."""

    return await queries.list_children(
        parent_ids=parent_id,
        q=q,
        status=status,
        slotted=slotted,
        limit=limit,
        workspace=workspace,
        db=db,
    )


@router.get("/things/tags", response_model=list[TagOut])
async def list_tags(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Every tag of the workspace, by name, whether a Thing has it or not:
    each with the tag it sits under (``parent_id``), its icon and color.
    ``things_count`` counts the Things of the tag itself; filtering by a tag
    (``?tag=``, ``tag:``) finds those of the tags below it too."""

    return await queries.list_tags(workspace=workspace, db=db)


@router.post(
    "/things/tags",
    response_model=TagOut,
    responses=error_responses(
        errors.TAG_PARENT_NOT_FOUND, errors.TAG_CYCLE, errors.TAG_TOO_DEEP, errors.TAG_NAME_TAKEN
    ),
)
async def create_tag(
    payload: TagCreate,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's tag of that name, whatever its case, made when there
    is none (as a Thing's tags are), with the parent, icon and color given
    set on it. It is listed until it is deleted, whether a Thing has it or not.
    With ``create_only`` (Tags → New tag) an existing tag of that name is not
    changed: 409 tag.name_taken."""

    return await tags.create_tag(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.patch(
    "/things/tags/{tag_id}",
    response_model=TagOut,
    responses=error_responses(
        errors.TAG_NOT_FOUND,
        errors.TAG_PARENT_NOT_FOUND,
        errors.TAG_CYCLE,
        errors.TAG_TOO_DEEP,
    ),
)
async def update_tag(
    tag_id: UUID,
    payload: TagPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Put the tag under another (``parent_id``; ``null``: at the top), five
    levels deep at most and never under itself or a tag below it, or set its
    icon (a name of the app's icon set or one emoji) or color; ``null``
    clears one, a key left out stays as it is."""

    return await tags.update_tag(
        tag_id=tag_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/tags/{tag_id}",
    response_model=TagDeletedOut,
    responses=error_responses(errors.TAG_NOT_FOUND, errors.TAG_THINGS_CHANGED),
)
async def delete_tag(
    tag_id: UUID,
    expected_things: int | None = Query(
        default=None,
        ge=0,
        description=(
            "How many Things the confirm said have the tag (its things_count). "
            "Another number now answers 409 tag.things_changed and deletes nothing."
        ),
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Delete the tag: it is taken off every Thing that has it (each gets a
    History entry, as a bulk edit's tag removal writes) and the tags under it
    move up to the tag it sat under, or to the top. All at once, or nothing.
    Answers how many Things it was taken off and how many tags moved up."""

    return await tags.delete_tag(
        tag_id=tag_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        expected_things=expected_things,
    )


@router.get("/things/shop-suggestion", response_model=ShopSuggestionOut)
async def shop_suggestion(
    domain: str = Query(
        max_length=253,
        pattern=r"^[a-z0-9-]+(\.[a-z0-9-]+)+$",
        description="A site's registrable domain, in lower case: aliexpress.com, rozetka.com.ua",
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The Shop the workspace's Things with a Link on that site name most often
    (on a tie, the one added last): what the form fills Shop with when a Link
    on it is pasted."""

    return await shops.shop_for_domain(domain=domain, workspace=workspace, db=db)


@router.get("/things/asset-ids/next", response_model=NextAssetIdOut)
async def next_asset_id(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The number a Thing created now without one named gets."""

    return await asset_ids.next_asset_id(workspace=workspace, db=db)


# Blank labels: Add blank's first code, as many free numbers as asked from
# a first one, and the highest printed, so the next Add blank starts past it.
# Things are numbered as before: a new Thing takes the next free number, a
# printed blank's code included (print blanks, then add Things, each taking
# the next printed code).
FREE_ASSET_IDS_MAX = 1000


@router.get("/things/asset-ids/blank-next", response_model=NextAssetIdOut)
async def blank_next_asset_id(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The first code Add blank offers: past every Thing's number and past
    the highest printed on a blank label in the workspace (from any device);
    ``null`` when that is past the largest there is."""

    return await asset_ids.blank_next(workspace=workspace, db=db)


@router.get("/things/asset-ids/free", response_model=FreeAssetIdsOut)
async def free_asset_ids(
    start: int = Query(ge=1, le=MAX_ASSET_ID, description="The first number to try"),
    count: int = Query(ge=1, le=FREE_ASSET_IDS_MAX),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The first ``count`` numbers from ``start`` up that no Thing of the
    workspace has, in order: the codes blank labels can print with. Fewer past
    the largest number there is."""

    return await asset_ids.free_asset_ids(start=start, count=count, workspace=workspace, db=db)


@router.post("/things/asset-ids/blanks-printed", response_model=NextAssetIdOut)
async def blanks_printed(
    payload: BlanksPrintedIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Blank labels were printed up to ``through`` (owners and editors):
    Add blank's first code goes past it, on every device. The mark only
    rises; a lower reprint leaves it. New Things are not affected: they still
    take the next free number, so they get the printed codes in order.
    Returns Add blank's next first code."""

    return await asset_ids.blanks_printed(
        through=payload.through,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.get(
    "/things/by-asset/{asset}",
    response_model=ThingOut,
    responses=error_responses(errors.THING_NOT_FOUND),
)
async def get_thing_by_asset(
    asset: str = Path(max_length=32, description="000-001, 000001 or 1, as Homebox reads it"),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The Thing a printed label (``/a/000-001``) points at."""

    return await asset_ids.thing_by_asset(label=asset, workspace=workspace, db=db)


@router.get(
    "/things/{thing_id}", response_model=ThingOut, responses=error_responses(errors.THING_NOT_FOUND)
)
async def get_thing(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.get_thing(thing_id=thing_id, workspace=workspace, db=db)


@router.patch(
    "/things/{thing_id}",
    response_model=ThingOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.ASSET_ID_TAKEN,
        errors.CLASS_NOT_FOUND,
        errors.FIELD_NOT_APPLICABLE,
        errors.INVALID_NUMBER,
        errors.INVALID_URL,
        errors.INVALID_FIELD_VALUE,
    ),
)
async def update_thing(
    thing_id: UUID,
    payload: ThingPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.update_thing(
        thing_id=thing_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/things/{thing_id}/duplicate",
    response_model=ThingOut,
    status_code=201,
    responses=error_responses(errors.THING_NOT_FOUND),
)
async def duplicate_thing(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """A copy of the Thing beside it, named ``<name> (copy)``: its details, purchase,
    notes, tags, classes, values, photos (in their order, the same cover) and
    documents (their names, kinds and order), each photo and document a file of its
    own; not its maintenance, what is inside, its slot or its history."""

    return await duplicate.duplicate_thing(
        thing_id=thing_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        store=store,
    )


@router.post(
    "/things/{thing_id}/move",
    response_model=ThingOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.PARENT_NOT_FOUND,
        errors.MOVE_CYCLE,
        errors.MOVE_QUANTITY,
        errors.SLOT_NOT_IN_CLASS,
        errors.SLOT_FULL,
    ),
)
async def move_thing(
    thing_id: UUID,
    payload: ThingMoveIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """Moves the Thing, or with a ``quantity`` below its own some of it: then
    the answer is the new Thing those went into (see ``ThingMoveIn``)."""

    return await commands.move_thing(
        thing_id=thing_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        store=store,
    )


@router.delete(
    "/things/{thing_id}",
    response_model=ThingDeletedOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.HAS_CHILDREN, errors.SUBTREE_CHANGED),
)
async def delete_thing(
    thing_id: UUID,
    children: ChildrenPolicy | None = Query(
        default=None,
        description=(
            "Required when the Thing holds others: move them to its parent, or delete "
            "them with it. Without it such a delete answers 409 thing.has_children."
        ),
    ),
    expected_descendants: int | None = Query(
        default=None,
        ge=0,
        description=(
            "With children=delete_subtree: how many Things the confirm said go with it "
            "(the Thing's descendants_count). Another number now answers 409 "
            "thing.subtree_changed and deletes nothing."
        ),
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """Its photos and documents (and those of a deleted subtree) go with it."""

    return await commands.delete_thing(
        thing_id=thing_id,
        children=children,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        store=store,
        expected_descendants=expected_descendants,
    )


@router.get(
    "/things/{thing_id}/events",
    response_model=ThingEventPageOut,
    responses=cursor_error_responses(error_responses(errors.THING_NOT_FOUND)),
)
async def list_thing_events(
    thing_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=2048),
    kind: HistoryKind = Query(default="all"),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The Thing's History, newest first: its history entries and its done
    maintenance entries in one feed. ``kind`` keeps the maintenance (done
    entries and the history entries about maintenance) or the rest; a page's
    cursor carries on its own ``kind`` only."""

    return await history_feed.list_history(
        thing_id=thing_id, limit=limit, cursor=cursor, kind=kind, workspace=workspace, db=db
    )


@router.delete(
    "/things/{thing_id}/events/{event_id}",
    status_code=204,
    responses=error_responses(errors.THING_NOT_FOUND, errors.EVENT_NOT_FOUND),
)
async def delete_thing_event(
    thing_id: UUID,
    event_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove one history entry, with the entries its save wrote (those that
    share its ``save_id``). The Thing itself does not change, and the delete is
    not recorded as a new entry."""

    await commands.delete_event(
        thing_id=thing_id,
        event_id=event_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )
