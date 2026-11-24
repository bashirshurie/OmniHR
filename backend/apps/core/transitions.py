"""The only way a status changes (SPEC §5): validate against the allowed map, save and
write an AuditLog entry, all in one transaction."""

from collections.abc import Iterable, Mapping

from django.db import transaction

from apps.audit.services import log_action

from .exceptions import BusinessRuleError


def transition(
    obj,
    to_status: str,
    actor,
    allowed_map: Mapping[str, Iterable[str]],
    *,
    field: str = "status",
    ip: str | None = None,
    action: str | None = None,
    extra_changes: dict | None = None,
    set_fields: dict | None = None,
):
    """Move `obj` to `to_status` if `allowed_map[current]` allows it.

    The row is re-read with SELECT ... FOR UPDATE so two concurrent transitions cannot both pass
    the check. Raises BusinessRuleError("invalid_transition", ..., 409) otherwise.
    `set_fields` ({field: value}) are written in the same save as the status (e.g. approved_at,
    approved_by), so a guard that refuses writes after the new status never sees a second save.
    Returns the saved instance; `obj` is updated in place as well.
    """
    model = type(obj)
    entity = model.__name__

    with transaction.atomic():
        locked = model._default_manager.select_for_update().get(pk=obj.pk)
        current = getattr(locked, field)

        if to_status not in allowed_map.get(current, ()):
            raise BusinessRuleError(
                "invalid_transition",
                f"{entity} cannot move from '{current}' to '{to_status}'.",
            )

        setattr(locked, field, to_status)
        update_fields = [field]
        for name, value in (set_fields or {}).items():
            setattr(locked, name, value)
            update_fields.append(name)
        if any(f.name == "updated_at" for f in model._meta.concrete_fields):
            update_fields.append("updated_at")
        locked.save(update_fields=update_fields)

        log_action(
            actor=actor,
            action=action or f"{entity.lower()}.{to_status}",
            entity=entity,
            entity_id=locked.pk,
            changes={field: [current, to_status], **(extra_changes or {})},
            ip=ip,
            # Tenant of the record itself (TenantModel); falls back to the actor's company.
            company_id=getattr(locked, "company_id", None),
        )

    for name in update_fields:
        setattr(obj, name, getattr(locked, name))
    return locked
