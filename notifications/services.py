
import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from .models import Notification, NotificationRecipient


logger = logging.getLogger(__name__)

User = get_user_model()


def broadcast_notification(notification_id, recipient_ids):
    """
    Broadcast a saved notification to each intended recipient.

    NotificationRecipient.id is used as the notification ID
    because read operations are performed on that record.
    """

    channel_layer = get_channel_layer()

    if channel_layer is None:
        logger.error("Notification channel layer is unavailable.")
        return

    recipient_records = (
        NotificationRecipient.objects
        .filter(
            notification_id=notification_id,
            recipient_id__in=recipient_ids
        )
        .select_related("notification")
    )

    for record in recipient_records:

        notification = record.notification

        payload = {
            "id": record.id,
            "title": notification.title,
            "message": notification.message,
            "type": notification.notification_type,
            "notification_type": notification.notification_type,
            "source_module": notification.source_module,
            "target_module": notification.target_module,
            "reference_id": notification.reference_id,
            "url": notification.url,
            "is_read": record.is_read,
            "created_at": record.created_at.isoformat(),
        }

        try:
            async_to_sync(channel_layer.group_send)(
                f"notifications_user_{record.recipient_id}",
                {
                    "type": "notification.message",
                    "notification": payload
                }
            )

        except Exception:
            logger.exception(
                "Notification broadcast failed for user %s",
                record.recipient_id
            )


def send_notification(
    title,
    message,
    notification_type,
    department=None,
    recipient=None,
    recipients=None,
    source_module="",
    target_module=None,
    reference_id=None,
    url="",
    sender=None
):
    """
    Central notification service.

    Supports:
        - Department notifications using Django Groups.
        - Individual user notifications.
        - Multiple user notifications.
        - Department-specific routing.
        - Database persistence.
        - Real-time WebSocket delivery.

    Backward compatibility:
        Existing calls using department="LABORATORY"
        continue to work. When target_module is omitted,
        the department becomes the target module.
    """

    users = {}

    department_name = ""

    # -------------------------------------------------
    # 1. RESOLVE DEPARTMENT USERS
    # -------------------------------------------------

    if department:

        if isinstance(department, Group):
            department_name = department.name.strip().upper()
        else:
            department_name = str(department).strip().upper()

        department_group = Group.objects.filter(
            name__iexact=department_name
        ).first()

        if department_group:

            department_users = User.objects.filter(
                groups=department_group,
                is_active=True
            ).distinct()

            for user in department_users:
                users[user.id] = user

        else:
            logger.warning(
                "Department group '%s' does not exist.",
                department_name
            )

    # -------------------------------------------------
    # 2. ADD INDIVIDUAL RECIPIENT
    # -------------------------------------------------

    if recipient and recipient.is_active:
        users[recipient.id] = recipient

    # -------------------------------------------------
    # 3. ADD MULTIPLE RECIPIENTS
    # -------------------------------------------------

    if recipients:

        for user in recipients:

            if user and user.is_active:
                users[user.id] = user

    # -------------------------------------------------
    # 4. VALIDATE RECIPIENTS
    # -------------------------------------------------

    if not users:

        logger.warning(
            "No recipients found for notification: %s",
            title
        )

        return None

    # -------------------------------------------------
    # 5. DETERMINE TARGET MODULE
    # -------------------------------------------------

    if target_module is not None:
        resolved_target_module = str(target_module).strip().upper()

    elif department_name:
        # Preserves existing department notification calls.
        resolved_target_module = department_name

    else:
        # Direct-recipient calls should specify their target
        # module explicitly when department routing is required.
        resolved_target_module = ""

    # -------------------------------------------------
    # 6. SAVE NOTIFICATION AND RECIPIENTS
    # -------------------------------------------------

    with transaction.atomic():

        notification = Notification.objects.create(
            title=title,
            message=message,
            notification_type=notification_type,
            source_module=str(source_module or "").strip().upper(),
            target_module=resolved_target_module,
            reference_id=reference_id,
            url=url,
            sender=sender
        )

        recipient_records = [
            NotificationRecipient(
                notification=notification,
                recipient=user
            )
            for user in users.values()
        ]

        NotificationRecipient.objects.bulk_create(
            recipient_records
        )

        recipient_ids = list(users.keys())

        # Broadcast only after the transaction commits.
        transaction.on_commit(
            lambda notification_id=notification.id,
                   ids=recipient_ids:
                broadcast_notification(
                    notification_id,
                    ids
                )
        )

    return notification
