"""Role helpers. Roles are Django auth Groups: Nurse, Dietitian, Admin.

Superusers and the Admin group implicitly have all access.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import ROLE_ADMIN, ROLE_DIETITIAN, ROLE_NURSE


def user_roles(user):
    if not user.is_authenticated:
        return set()
    roles = set(user.groups.values_list("name", flat=True))
    if user.is_superuser:
        roles.add(ROLE_ADMIN)
    return roles


def has_role(user, *roles):
    granted = user_roles(user)
    if ROLE_ADMIN in granted:
        return True
    return bool(granted.intersection(roles))


def is_nurse(user):
    return has_role(user, ROLE_NURSE)


def is_dietitian(user):
    return has_role(user, ROLE_DIETITIAN)


def is_admin(user):
    return has_role(user, ROLE_ADMIN)


def role_required(*roles):
    """View decorator: require login + one of the given roles (Admin always passes)."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(request, *args, **kwargs):
            if not has_role(request.user, *roles):
                raise PermissionDenied("You do not have the required role for this action.")
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
