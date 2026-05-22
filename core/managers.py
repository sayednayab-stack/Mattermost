import uuid
from django.contrib.auth.base_user import BaseUserManager
from django.utils import timezone


class StaffUserManager(BaseUserManager):
    """
    Custom manager for StaffUser where email is the unique identifier.
    """

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email)
        extra_fields.setdefault("status", "PENDING")
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", "REZOLV_OPS")
        extra_fields.setdefault("status", "ACTIVE")
        extra_fields.setdefault("first_name", "Admin")
        extra_fields.setdefault("last_name", "User")
        extra_fields.setdefault("company", "Rezolv")

        if extra_fields.get("role") != "REZOLV_OPS":
            raise ValueError("Superuser must have REZOLV_OPS role")
        if extra_fields.get("status") != "ACTIVE":
            raise ValueError("Superuser must have ACTIVE status")

        return self.create_user(email, password, **extra_fields)

    def active(self):
        return self.filter(status="ACTIVE")

    def pending(self):
        return self.filter(status="PENDING")
