from decimal import Decimal

from django.core.management.base import BaseCommand

from subscriptions.models import Plan


# Paid plans to create. Free is left untouched (it already exists).
# A limit of None means "unlimited". Prices are in EUR.
PAID_PLANS = [
    {
        "plan_type": Plan.PLAN_STARTER,
        "defaults": {
            "name": "Starter",
            "currency": "eur",
            "price_monthly": Decimal("19.00"),
            "price_yearly": Decimal("190.00"),
            "products_limit": 300,
            "users_limit": 3,
            "locations_limit": 1,
            "monthly_sales_limit": None,
            "alerts_per_week": 20,
            "traceability": False,
            "support": "Email support",
            "features": [
                "Up to 300 products",
                "3 team members",
                "1 location",
                "20 alerts per week",
                "Email support",
            ],
            "is_recommended": False,
            "is_active": True,
            "sort_order": 1,
        },
    },
    {
        "plan_type": Plan.PLAN_PROFESSIONAL,
        "defaults": {
            "name": "Professional",
            "currency": "eur",
            "price_monthly": Decimal("49.00"),
            "price_yearly": Decimal("490.00"),
            "products_limit": None,      # unlimited
            "users_limit": 10,
            "locations_limit": None,     # unlimited
            "monthly_sales_limit": None,
            "alerts_per_week": None,     # unlimited
            "traceability": True,
            "support": "Priority support",
            "features": [
                "Unlimited products",
                "10 team members",
                "Unlimited locations",
                "Unlimited alerts",
                "Full traceability",
                "Priority support",
            ],
            "is_recommended": True,
            "is_active": True,
            "sort_order": 2,
        },
    },
]


class Command(BaseCommand):
    help = "Create the paid subscription plans (Starter, Professional). Safe to run repeatedly."

    def handle(self, *args, **options):
        for entry in PAID_PLANS:
            plan, created = Plan.objects.get_or_create(
                plan_type=entry["plan_type"],
                defaults=entry["defaults"],
            )
            if created:
                self.stdout.write(self.style.SUCCESS(f"Created plan: {plan.name}"))
            else:
                self.stdout.write(
                    f"Plan already exists, left unchanged: {plan.name} "
                    f"(edit it in the admin panel if needed)"
                )

        self.stdout.write(self.style.SUCCESS("Done."))
