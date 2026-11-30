"""Maintenance rules: a name and a search; every Thing the search finds is
under the rule, each one snoozed or ignored there on its own."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.maintenance import rules
from app.contracts.maintenance import (
    MaintenanceRuleIn,
    MaintenanceRuleOut,
    MaintenanceRulePatch,
    MaintenanceRulesOut,
    MaintenanceRuleThingIn,
    MaintenanceRuleThingsOut,
    MaintenanceRuleThingStateOut,
    RuleShow,
)
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["maintenance"])
_RULE = error_responses(errors.MAINTENANCE_RULE_NOT_FOUND)


@router.get("/maintenance/rules", response_model=MaintenanceRulesOut)
async def list_rules(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's rules by name, each with what its search finds now
    (less the snoozed and ignored) and how much of it is overdue, counted
    from the reader's day: the zone chosen in Preferences, else the one its
    browser reported, else UTC."""

    return await rules.list_rules(workspace, db)


@router.post(
    "/maintenance/rules",
    response_model=MaintenanceRuleOut,
    status_code=201,
    responses=error_responses(errors.QUERY_INVALID, errors.MAINTENANCE_RULE_LIMIT),
)
async def create_rule(
    payload: MaintenanceRuleIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """A rule: its search is read as the Things page reads it; one that does
    not read answers 422 thing.query_invalid with its span."""

    return await rules.create_rule(payload, workspace, db, mutation_uow_factory(db))


@router.get("/maintenance/rules/{rule_id}", response_model=MaintenanceRuleOut, responses=_RULE)
async def get_rule(
    rule_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await rules.get_rule(rule_id, workspace, db)


@router.patch(
    "/maintenance/rules/{rule_id}",
    response_model=MaintenanceRuleOut,
    responses=error_responses(errors.MAINTENANCE_RULE_NOT_FOUND, errors.QUERY_INVALID),
)
async def update_rule(
    rule_id: UUID,
    payload: MaintenanceRulePatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await rules.update_rule(rule_id, payload, workspace, db, mutation_uow_factory(db))


@router.delete("/maintenance/rules/{rule_id}", status_code=204, responses=_RULE)
async def delete_rule(
    rule_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The rule, with its snoozes and ignores; its Things stay as they are."""

    await rules.delete_rule(rule_id, workspace, db, mutation_uow_factory(db))
    return Response(status_code=204)


@router.get(
    "/maintenance/rules/{rule_id}/things",
    response_model=MaintenanceRuleThingsOut,
    responses=_RULE,
)
async def rule_things(
    rule_id: UUID,
    show: RuleShow = "matching",
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The Things under the rule, by due day (the undated last), then name:
    what its search finds now less the snoozed and ignored (``matching``),
    the snoozed ones or the ignored ones. At most 200; ``total`` says how
    many there are."""

    return await rules.rule_things(rule_id, show, workspace, db)


@router.put(
    "/maintenance/rules/{rule_id}/things/{thing_id}",
    response_model=MaintenanceRuleThingStateOut,
    responses=error_responses(errors.MAINTENANCE_RULE_NOT_FOUND, errors.THING_NOT_FOUND),
)
async def set_rule_thing(
    rule_id: UUID,
    thing_id: UUID,
    payload: MaintenanceRuleThingIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """One Thing under the rule: snoozed until a day (hidden before it, back
    on it while the search still finds it), ignored (hidden until this is
    sent again without it), or neither."""

    return await rules.set_thing(
        rule_id, thing_id, payload, workspace, db, mutation_uow_factory(db)
    )
