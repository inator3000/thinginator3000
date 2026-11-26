"""The dashboard's routes: the member's dashboards and their cards. Every
member reads the shared dashboards and their own; owners and editors change
the shared ones, a member their own."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from inator_backend_kit import DEFAULT_REQUEST_BODY_MAX_BYTES, request_body_limit
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.dashboard import all_pages, cards, definitions, pages
from app.application.things import queries
from app.contracts.dashboard import (
    ChartCardIn,
    ChartContentIn,
    ChartPreviewOut,
    DashboardCardOut,
    DashboardCardPatch,
    DashboardCardPreviewOut,
    DashboardCardsOut,
    DashboardDefinition,
    DashboardDefinitionSaveIn,
    DashboardImportIn,
    DashboardIn,
    DashboardLastIn,
    DashboardLayoutIn,
    DashboardOrderIn,
    DashboardPageOut,
    DashboardPatch,
    DashboardsDefinition,
    DashboardsDefinitionSaveIn,
    DashboardsImportIn,
    DashboardsOut,
    DuplicateCardIn,
    GroupCardIn,
    GroupContentIn,
    GroupPreviewOut,
    QueryCardIn,
)
from app.contracts.json_bounds import max_json_length
from app.contracts.things import DashboardOut
from app.transport.dependencies import (
    get_dashboard_context,
    get_db,
    get_thing_context,
    mutation_uow_factory,
)
from app.transport.http_errors import error_responses

router = APIRouter(tags=["things"])

# A save takes the longest body its model allows written in ASCII without
# escapes (every page and card at the limits), never less than the kit's
# default: what the editor was given is saved back. The editor reads the cap with what it edits
# (``Definition-Max-Bytes``) and says so before it sends more.
PAGE_SAVE_MAX_BYTES = max(
    DEFAULT_REQUEST_BODY_MAX_BYTES, max_json_length(DashboardDefinitionSaveIn)
)
PAGES_SAVE_MAX_BYTES = max(
    DEFAULT_REQUEST_BODY_MAX_BYTES, max_json_length(DashboardsDefinitionSaveIn)
)


def _edit_headers(what: str) -> dict:
    """The OpenAPI of the headers a definition is read for editing with."""

    return {
        200: {
            "headers": {
                "Definition-Digest": {
                    "description": f"{what}'s digest: the save's ``read_digest``",
                    "schema": {"type": "string"},
                },
                "Definition-Max-Bytes": {
                    "description": "The longest body (bytes) the save takes",
                    "schema": {"type": "integer"},
                },
            }
        }
    }


def _for_editing(response: Response, definition, max_bytes: int) -> None:
    response.headers["Definition-Digest"] = definitions.definition_digest(definition)
    response.headers["Definition-Max-Bytes"] = str(max_bytes)


ReaderDay = Annotated[
    date | None,
    Query(
        description=(
            "The reader's calendar day: what is overdue and how many days are left "
            "count from it. A day further than one from the server's UTC day reads as "
            "the nearest such day; without it, the UTC day."
        )
    ),
]


@router.get("/dashboard", response_model=DashboardOut)
async def dashboard(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    today: ReaderDay = None,
):
    return await queries.dashboard(workspace=workspace, db=db, today=today)


@router.get("/dashboards", response_model=DashboardsOut)
async def list_dashboards(
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """The dashboards the member sees: the shared ones, then their own. A
    workspace without one gets "Home", of the default cards."""

    return await cards.list_dashboards(
        workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.post(
    "/dashboards",
    response_model=DashboardPageOut,
    status_code=201,
    responses=error_responses(errors.WORKSPACE_EDITOR_REQUIRED, errors.DASHBOARD_LIMIT),
)
async def create_dashboard(
    payload: DashboardIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A new dashboard without cards, last of its scope: shared with the
    workspace (owners and editors), or the member's own (any member, viewers
    too; only they see it)."""

    return await pages.create_dashboard(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.put(
    "/dashboards/order",
    response_model=DashboardsOut,
    responses=error_responses(
        errors.DASHBOARD_NOT_FOUND, errors.WORKSPACE_EDITOR_REQUIRED, errors.DASHBOARD_ORDER_STALE
    ),
)
async def order_dashboards(
    payload: DashboardOrderIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """The shared dashboards, or the member's own, each once in the order
    wanted; 409 when they are not the ones there are now."""

    return await pages.order_dashboards(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.put(
    "/dashboards/last",
    status_code=204,
    responses=error_responses(errors.DASHBOARD_NOT_FOUND),
)
async def remember_dashboard(
    payload: DashboardLastIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """The dashboard the member opened last: ``last_id`` of ``GET /dashboards``."""

    await pages.remember_dashboard(
        dashboard_id=payload.id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.patch(
    "/dashboards/{dashboard_id}",
    response_model=DashboardPageOut,
    responses=error_responses(
        errors.DASHBOARD_NOT_FOUND, errors.WORKSPACE_EDITOR_REQUIRED, errors.DASHBOARD_LIMIT
    ),
)
async def update_dashboard(
    dashboard_id: UUID,
    payload: DashboardPatch,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A new name; ``scope: shared`` makes an owner's or editor's own
    dashboard the workspace's."""

    return await pages.update_dashboard(
        dashboard_id=dashboard_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/dashboards/{dashboard_id}",
    status_code=204,
    responses=error_responses(
        errors.DASHBOARD_NOT_FOUND, errors.WORKSPACE_EDITOR_REQUIRED, errors.DASHBOARD_LAST_SHARED
    ),
)
async def delete_dashboard(
    dashboard_id: UUID,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """The dashboard and its cards. The workspace keeps one shared dashboard."""

    await pages.delete_dashboard(
        dashboard_id=dashboard_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.get(
    "/dashboards/definition",
    response_model=DashboardsDefinition,
    responses=_edit_headers("With editable, the pages'"),
)
async def export_dashboards(
    response: Response,
    editable: Annotated[bool, Query()] = False,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """All the member's pages as one JSON: the shared ones in
    their order, then their own, each with its ``id``, ``scope``, name and
    cards, as ``PUT`` here and ``POST /dashboards/import-pages`` take them.
    ``editable``: only the pages the member may change (a viewer's own),
    as Edit all pages shows them, with the ``Definition-Digest`` ``PUT``
    here names them by and the longest body it takes
    (``Definition-Max-Bytes``)."""

    out = await all_pages.export_pages(workspace=workspace, db=db, editable=editable)
    if editable:
        _for_editing(response, out, PAGES_SAVE_MAX_BYTES)
    return out


@router.put(
    "/dashboards/definition",
    response_model=DashboardsOut,
    responses=error_responses(errors.DASHBOARD_DEFINITION_STALE),
)
@request_body_limit(PAGES_SAVE_MAX_BYTES)
async def save_dashboards_definition(
    payload: DashboardsDefinitionSaveIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """The pages the member may change become ``definition``'s, all at once:
    names, scopes, order and cards; a page without ``id`` is the page read
    of the same name and scope (case and the spaces around it
    aside) when only one is and no ``id`` names it, else it is added (more
    than one: a 422 at its ``name``); a page read and left out is
    deleted, when ``delete`` names exactly those.
    ``read_digest`` is the ``Definition-Digest`` of what ``GET`` here
    (``editable=true``) gave the editor; pages that are no longer that are
    a 409 ``dashboard.definition_stale``. What
    does not hold is a 422 naming where it is (``loc``: ``body, definition,
    pages, 1, cards, 2, query``; ``body, delete``), and nothing is saved. A
    viewer's file holds their own pages only: a shared one is a problem of
    its page, read-only."""

    return await all_pages.save_pages(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.post(
    "/dashboards/import-pages",
    response_model=DashboardsOut,
    status_code=201,
    responses=error_responses(errors.WORKSPACE_EDITOR_REQUIRED, errors.DASHBOARD_LIMIT),
)
async def import_dashboards(
    payload: DashboardsImportIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A file of pages (as ``GET /dashboards/definition`` gives it; an
    ``id`` is not read), each page as ``pages`` plans it, all at once or not
    at all: ``add`` a new page, last of its scope; ``replace`` the page of
    the same name in that scope the member may change, where it is (none,
    or more than one: a 422); or ``skip`` it. A plan entry's ``scope`` is
    ``shared`` (owners and editors) or ``personal``; none, the file's. Each
    page is planned once and not all are skipped; what does not hold is a
    422 as ``PUT /dashboards/definition``'s (``loc``: ``body, pages, 1,
    mode``), and nothing is imported. A skipped page's searches are not
    checked, its shape is. None is deleted."""

    return await all_pages.import_pages(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.get(
    "/dashboards/{dashboard_id}/definition",
    response_model=DashboardDefinition,
    responses={**error_responses(errors.DASHBOARD_NOT_FOUND), **_edit_headers("The page")},
)
async def export_dashboard(
    dashboard_id: UUID,
    response: Response,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """The dashboard as JSON: its name and its cards in
    order, as ``PUT`` here and ``POST /dashboards/import`` take them. Any
    member who sees the dashboard may read it. ``Definition-Digest`` is
    what ``PUT`` here names it by, ``Definition-Max-Bytes`` the longest body
    it takes."""

    out = await definitions.export_dashboard(dashboard_id=dashboard_id, workspace=workspace, db=db)
    _for_editing(response, out, PAGE_SAVE_MAX_BYTES)
    return out


@router.put(
    "/dashboards/{dashboard_id}/definition",
    response_model=DashboardCardsOut,
    responses=error_responses(
        errors.DASHBOARD_NOT_FOUND,
        errors.WORKSPACE_EDITOR_REQUIRED,
        errors.DASHBOARD_DEFINITION_STALE,
    ),
)
@request_body_limit(PAGE_SAVE_MAX_BYTES)
async def save_dashboard_definition(
    dashboard_id: UUID,
    payload: DashboardDefinitionSaveIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """The dashboard's name and cards become ``definition``'s, all at once: a
    card not in it goes. ``read_digest`` is the ``Definition-Digest`` of the
    definition the editor was given (``GET`` here); when the dashboard is no
    longer that, it is a 409 ``dashboard.definition_stale`` and nothing is saved. A search that
    does not read or a field that is not the price or a number field is a 422
    naming where it is (``loc``: ``body, definition, cards, 2, query``), and
    nothing is saved."""

    return await definitions.save_definition(
        dashboard_id=dashboard_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/dashboards/import",
    response_model=DashboardPageOut,
    status_code=201,
    responses=error_responses(errors.WORKSPACE_EDITOR_REQUIRED, errors.DASHBOARD_LIMIT),
)
async def import_dashboard(
    payload: DashboardImportIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A new dashboard, last of its scope, of a definition (as ``GET
    /dashboards/{id}/definition`` gives it): shared with the workspace
    (owners and editors) or the member's own (any member). It never changes
    a dashboard that is there. Problems are a 422 as ``PUT
    /dashboards/{id}/definition``'s, under ``definition``."""

    return await definitions.import_dashboard(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.get(
    "/dashboards/{dashboard_id}/cards",
    response_model=DashboardCardsOut,
    responses=error_responses(errors.DASHBOARD_NOT_FOUND),
)
async def dashboard_cards(
    dashboard_id: UUID,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
    today: ReaderDay = None,
):
    """The dashboard's cards in order, shown and hidden ones, each with what
    it shows computed here. A card whose figures take longer than a few
    seconds says so (``error: slow``); the others still come. Maintenance
    ``due`` counts from ``today``."""

    return await cards.list_cards(
        dashboard_id=dashboard_id, workspace=workspace, db=db, today=today
    )


_QUERY_ERRORS = (errors.QUERY_INVALID, errors.DASHBOARD_FIELD_INVALID)
_CARD_WRITE_ERRORS = (errors.DASHBOARD_CARD_NOT_FOUND, errors.WORKSPACE_EDITOR_REQUIRED)


@router.post(
    "/dashboard-cards/preview",
    response_model=DashboardCardPreviewOut,
    responses=error_responses(errors.DASHBOARD_FIELD_INVALID),
)
async def preview_dashboard_card(
    payload: QueryCardIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
    today: ReaderDay = None,
):
    """What a card would show, without adding it. A search that does not
    read comes back as the card's ``error: query`` with its span."""

    return await cards.preview_card(payload=payload, workspace=workspace, db=db, today=today)


@router.post(
    "/dashboards/{dashboard_id}/cards",
    response_model=DashboardCardOut,
    status_code=201,
    responses=error_responses(
        *_QUERY_ERRORS,
        errors.DASHBOARD_NOT_FOUND,
        errors.WORKSPACE_EDITOR_REQUIRED,
        errors.DASHBOARD_CARD_LIMIT,
    ),
)
async def create_dashboard_card(
    dashboard_id: UUID,
    payload: QueryCardIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
    today: ReaderDay = None,
):
    """A card at the end of the dashboard: the Things a search finds counted,
    added up or averaged by a field, the top of them by it, or the first of
    them in the search's own sort."""

    return await cards.create_card(
        dashboard_id=dashboard_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        today=today,
    )


@router.post(
    "/dashboard-groups/preview",
    response_model=GroupPreviewOut,
    responses=error_responses(errors.DASHBOARD_FIELD_INVALID),
)
async def preview_dashboard_group(
    payload: GroupCardIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """What a group's tiles would show, without saving them. A tile whose
    search does not read comes back with ``error: query`` and its span."""

    return await cards.preview_group(payload=payload, workspace=workspace, db=db)


@router.post(
    "/dashboards/{dashboard_id}/groups",
    response_model=DashboardCardOut,
    status_code=201,
    responses=error_responses(
        *_QUERY_ERRORS,
        errors.DASHBOARD_NOT_FOUND,
        errors.WORKSPACE_EDITOR_REQUIRED,
        errors.DASHBOARD_CARD_LIMIT,
    ),
)
async def create_dashboard_group(
    dashboard_id: UUID,
    payload: GroupCardIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A group of tiles at the end of the dashboard, each tile the figure of
    its own search. A tile whose search does not read is refused with its
    index (``tile``), which search (``part``) and the span."""

    return await cards.create_group(
        dashboard_id=dashboard_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.put(
    "/dashboard-cards/{card_id}/group",
    response_model=DashboardCardOut,
    responses=error_responses(
        *_CARD_WRITE_ERRORS,
        *_QUERY_ERRORS,
        errors.DASHBOARD_CARD_SHAPE,
    ),
)
async def save_dashboard_group(
    card_id: UUID,
    payload: GroupContentIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A group's title, click-through and tiles, all at once: the tiles sent,
    in their order, replace the ones it had (one that does not check leaves
    the group as it was)."""

    return await cards.save_group(
        card_id=card_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/dashboard-charts/preview",
    response_model=ChartPreviewOut,
    responses=error_responses(errors.DASHBOARD_FIELD_INVALID),
)
async def preview_dashboard_chart(
    payload: ChartContentIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """What a chart would show, without saving it. A search that does not
    read comes back as ``chart.error: query`` with its span."""

    return await cards.preview_chart(payload=payload, workspace=workspace, db=db)


@router.post(
    "/dashboards/{dashboard_id}/charts",
    response_model=DashboardCardOut,
    status_code=201,
    responses=error_responses(
        *_QUERY_ERRORS,
        errors.DASHBOARD_NOT_FOUND,
        errors.WORKSPACE_EDITOR_REQUIRED,
        errors.DASHBOARD_CARD_LIMIT,
    ),
)
async def create_dashboard_chart(
    dashboard_id: UUID,
    payload: ChartCardIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A chart at the end of the dashboard: its search's Things counted or
    added up per week, month or year by when they were bought or added."""

    return await cards.create_chart(
        dashboard_id=dashboard_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.put(
    "/dashboard-cards/{card_id}/chart",
    response_model=DashboardCardOut,
    responses=error_responses(
        *_CARD_WRITE_ERRORS,
        *_QUERY_ERRORS,
        errors.DASHBOARD_CARD_SHAPE,
    ),
)
async def save_dashboard_chart(
    card_id: UUID,
    payload: ChartContentIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
):
    """A chart's search, measure, periods, title and click-through, all at once."""

    return await cards.save_chart(
        card_id=card_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.patch(
    "/dashboard-cards/{card_id}",
    response_model=DashboardCardOut,
    responses=error_responses(
        *_CARD_WRITE_ERRORS,
        *_QUERY_ERRORS,
        errors.DASHBOARD_CARD_SHAPE,
    ),
)
async def update_dashboard_card(
    card_id: UUID,
    payload: DashboardCardPatch,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
    today: ReaderDay = None,
):
    """A card's title, click-through, search, aggregate, field or top."""

    return await cards.update_card(
        card_id=card_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        today=today,
    )


@router.delete(
    "/dashboard-cards/{card_id}",
    status_code=204,
    responses=error_responses(*_CARD_WRITE_ERRORS),
)
async def delete_dashboard_card(
    card_id: UUID,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """A card goes, with its tiles."""

    await cards.delete_card(
        card_id=card_id, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.post(
    "/dashboard-cards/{card_id}/duplicate",
    response_model=DashboardCardOut,
    status_code=201,
    responses=error_responses(
        *_CARD_WRITE_ERRORS,
        errors.DASHBOARD_NOT_FOUND,
        errors.DASHBOARD_CARD_LIMIT,
    ),
)
async def duplicate_dashboard_card(
    card_id: UUID,
    payload: DuplicateCardIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
    today: ReaderDay = None,
):
    """A copy of the card with its tiles, right after it, or at the end of
    another dashboard the member may change."""

    return await cards.duplicate_card(
        card_id=card_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        today=today,
    )


@router.put(
    "/dashboards/{dashboard_id}/layout",
    response_model=DashboardCardsOut,
    responses=error_responses(
        errors.DASHBOARD_NOT_FOUND,
        errors.WORKSPACE_EDITOR_REQUIRED,
        errors.DASHBOARD_LAYOUT_STALE,
    ),
)
async def save_dashboard_layout(
    dashboard_id: UUID,
    payload: DashboardLayoutIn,
    workspace: OperationContext = Depends(get_dashboard_context),
    db: AsyncSession = Depends(get_db),
    today: ReaderDay = None,
):
    """Every card of the dashboard in a new order, each in its column, across
    the row or not, hidden or not. Other cards than the dashboard has now
    (another member added or removed one meanwhile) are refused: read the
    cards again."""

    return await cards.save_layout(
        dashboard_id=dashboard_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        today=today,
    )
