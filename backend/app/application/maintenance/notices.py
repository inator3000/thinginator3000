"""The events Thinginator tells its accounts about, in the order Settings →
Notifications lists them, with each one's default per channel. The keys are
stored with every notification and preference: rename one with a migration."""

from __future__ import annotations

from inator_backend_kit.notifications import Channel, EventRegistry, NotificationEvent

MAINTENANCE_DUE = "maintenance.due"
MAINTENANCE_OVERDUE = "maintenance.overdue"
MAINTENANCE_DIGEST = "maintenance.digest"
MAINTENANCE_RULE = "maintenance.rule"

# Settings → Notifications lists them in this order. The in-app list gets
# each entry; a device gets the one digest a day unless the account asks
# for more. The digest's push default is the old switch's (off).
EVENTS = EventRegistry(
    [
        NotificationEvent(
            MAINTENANCE_DUE,
            "Maintenance due",
            "On an entry's day, at the time set under Maintenance.",
            defaults={Channel.INBOX: True, Channel.PUSH: False},
        ),
        NotificationEvent(
            MAINTENANCE_OVERDUE,
            "Maintenance overdue",
            "An entry is still open the day after its day.",
            defaults={Channel.INBOX: True, Channel.PUSH: False},
        ),
        NotificationEvent(
            MAINTENANCE_RULE,
            "Maintenance rule",
            "A thing starts to match a maintenance rule or is back after a snooze, "
            "or a rule no longer works.",
            defaults={Channel.INBOX: True, Channel.PUSH: False},
        ),
        NotificationEvent(
            MAINTENANCE_DIGEST,
            "Daily maintenance digest",
            "Once a day per workspace: what is overdue and due today.",
            defaults={Channel.INBOX: False, Channel.PUSH: False},
        ),
    ]
)
