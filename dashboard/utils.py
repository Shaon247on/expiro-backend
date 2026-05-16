from django.db.models import Count, Q
from django.db.models.functions import ExtractMonth

from products .models import Product
from accounts.enums import RoleChoices
from accounts.models import User


from products.models import ProductUnitLabel, ProductUnitStatusChoices
from accounts.enums import RoleChoices


def get_team_user_ids(user):

    if user.role == RoleChoices.ADMIN:

        staff_ids = User.objects.filter(
            role=RoleChoices.STAFF,
            staff_invitation__invited_by=user
        ).values_list("id", flat=True)

        return list(staff_ids) + [user.id]

    elif user.role == RoleChoices.STAFF:

        invitation = getattr(user, "staff_invitation", None)
        admin = invitation.invited_by if invitation else None

        return [user.id, admin.id] if admin else [user.id]

    return [user.id]