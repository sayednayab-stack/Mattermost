from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

StaffUser = get_user_model()


class Command(BaseCommand):
    help = "Ensure the dev admin user exists (created during auto-auth setup)"

    def handle(self, *args, **options):
        if not settings.DEBUG:
            self.stdout.write("Not in DEBUG mode. Skipping.")
            return

        email = "admin@rezolv.dev"
        password = "devadmin123"

        user, created = StaffUser.objects.get_or_create(
            email=email,
            defaults={
                "first_name": "Dev",
                "last_name": "Admin",
                "role": StaffUser.RoleChoices.REZOLV_OPS,
                "company": "Rezolv",
                "status": StaffUser.StatusChoices.ACTIVE,
            },
        )

        if created:
            user.set_password(password)
            user.save(update_fields=["password"])
            self.stdout.write(self.style.SUCCESS(
                f"Dev admin created: {email} / {password}"
            ))
        else:
            user.status = StaffUser.StatusChoices.ACTIVE
            user.role = StaffUser.RoleChoices.REZOLV_OPS
            user.set_password(password)
            user.save(update_fields=["status", "role", "password"])
            self.stdout.write(self.style.SUCCESS(
                f"Dev admin updated: {email}"
            ))
