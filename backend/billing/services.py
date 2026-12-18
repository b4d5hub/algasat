from dataclasses import dataclass

from django.utils import timezone


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    price: int
    zones: int
    maximum: int
    recipients: int
    history: bool = False
    export: bool = False


PLANS = {
    plan.key: plan for plan in (
        Plan("essentiel", "Essentiel", 149, 1, 15, 0),
        Plan("pro", "Pro", 449, 5, 30, 3, True),
        Plan("institution", "Institution", 1900, 25, 50, 10, True, True),
    )
}


def active_plan(workspace):
    if workspace and workspace.expires_on and not workspace.cancelled and workspace.expires_on >= timezone.localdate():
        return PLANS.get(workspace.plan)
    return None
