from datetime import date

from django.conf import settings

from .models import OPEN_REFERRAL_STATUSES, Referral, Screening
from .permissions import is_admin, is_dietitian, is_nurse, user_roles

DISCLAIMER = (
    "Decision support only — this tool helps identify nutrition risk and does not "
    "replace clinical judgment or local hospital policy."
)


def nav_counts(request):
    """Sidebar badges + role flags available in every template."""
    user = request.user
    base = {"DEMO_MODE": settings.DEMO_MODE, "DISCLAIMER": DISCLAIMER}
    if not user.is_authenticated:
        return base

    today = date.today()
    open_refs = Referral.objects.filter(status__in=OPEN_REFERRAL_STATUSES).count()
    reassess_today = (
        Screening.objects.filter(reassessment_due__lte=today, reassessment_due__isnull=False)
        .values("patient")
        .distinct()
        .count()
    )
    overdue = Screening.objects.filter(reassessment_due__lt=today).count()
    base.update(
        {
            "nav_open_referrals": open_refs or "",
            "nav_reassess_today": reassess_today or "",
            "nav_overdue_total": overdue or "",
            "role_is_nurse": is_nurse(user),
            "role_is_dietitian": is_dietitian(user),
            "role_is_admin": is_admin(user),
            "user_roles": sorted(user_roles(user)),
        }
    )
    return base
