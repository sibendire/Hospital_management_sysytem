
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import NotificationRecipient


def get_requested_module(request):
    """
    Read and normalize the requested department.

    No module means the original all-notifications behaviour.
    """

    module = request.GET.get("module", "").strip().upper()

    if len(module) > 100:
        return None

    return module


@login_required
@require_GET
def notification_feed(request):

    module = get_requested_module(request)

    if module is None:
        return JsonResponse(
            {"error": "Invalid notification module."},
            status=400
        )

    queryset = (
        NotificationRecipient.objects
        .filter(recipient=request.user)
        .select_related("notification")
    )

    if module:
        queryset = queryset.filter(
            notification__target_module=module
        )

    notifications = queryset.order_by("-created_at")[:30]

    unread_queryset = NotificationRecipient.objects.filter(
        recipient=request.user,
        is_read=False
    )

    if module:
        unread_queryset = unread_queryset.filter(
            notification__target_module=module
        )

    unread_count = unread_queryset.count()

    data = []

    for item in notifications:

        notification = item.notification

        data.append({
            "id": item.id,
            "title": notification.title,
            "message": notification.message,
            "type": notification.notification_type,
            "notification_type": notification.notification_type,
            "source_module": notification.source_module,
            "target_module": notification.target_module,
            "reference_id": notification.reference_id,
            "url": notification.url,
            "is_read": item.is_read,
            "created_at": item.created_at.isoformat(),
        })

    return JsonResponse({
        "notifications": data,
        "unread_count": unread_count,
        "module": module,
    })


@login_required
@require_POST
def mark_notification_read(request, notification_id):

    notification = get_object_or_404(
        NotificationRecipient,
        id=notification_id,
        recipient=request.user
    )

    if not notification.is_read:

        notification.is_read = True
        notification.read_at = timezone.now()

        notification.save(
            update_fields=[
                "is_read",
                "read_at"
            ]
        )

    return JsonResponse({
        "success": True,
        "message": "Notification marked as read."
    })


@login_required
@require_POST
def mark_all_notifications_read(request):

    module = get_requested_module(request)

    if module is None:
        return JsonResponse(
            {"error": "Invalid notification module."},
            status=400
        )

    queryset = NotificationRecipient.objects.filter(
        recipient=request.user,
        is_read=False
    )

    if module:
        queryset = queryset.filter(
            notification__target_module=module
        )

    updated_count = queryset.update(
        is_read=True,
        read_at=timezone.now()
    )

    return JsonResponse({
        "success": True,
        "message": "Notifications marked as read.",
        "updated_count": updated_count,
        "module": module,
    })
