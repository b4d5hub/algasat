from django.conf import settings
from rest_framework.permissions import BasePermission

from billing.services import active_plan
from .errors import ApiError


def workspace_of(request):
    workspace = getattr(request.user, "workspace", None)
    if workspace is None:
        raise ApiError("no_workspace", "This account has no workspace.", 403)
    return workspace


def plan_of(request):
    plan = active_plan(workspace_of(request))
    if plan is None:
        raise ApiError("subscription_required", "An active plan is required.", 402)
    return plan


def history_days(plan):
    return settings.PLAN_HISTORY_DAYS.get(plan.key, 7)


class HasActivePlan(BasePermission):
    def has_permission(self, request, view):
        if request.user.is_authenticated:
            plan_of(request)
        return request.user.is_authenticated
