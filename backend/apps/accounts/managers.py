"""Custom user manager for email-based authentication without usernames."""

from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    """Manager for ClickBuy's email-primary User model."""

    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        """Normalize and lowercase the entire email address for case-insensitive identity."""
        normalized = super().normalize_email(email or "")
        return normalized.strip().lower()

    def _create_user(self, email, password, **extra_fields):
        """Create and persist a User with normalized email and hashed password."""
        if not email or not str(email).strip():
            raise ValueError("An email address is required.")

        normalized_email = self.normalize_email(email)
        user = self.model(email=normalized_email, **extra_fields)
        if password is not None:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        """Create a standard ClickBuy user."""
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("is_active", True)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        """Create a Django superuser with full administrative flags."""
        if not password:
            raise ValueError("Superusers must have a password.")

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)
