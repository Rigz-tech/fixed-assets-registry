from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PharmacyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pharmacy"
    verbose_name = _("Pharmacy Management")

    def ready(self):
        """
        Initialize pharmacy app when Django starts.
        Registers signals without requiring additional modules.
        """
        try:
            # Import signals to register them
            import pharmacy.signals  # noqa F401
        except ImportError as e:
            # Only raise the error if it's not about missing signals.py
            if "No module named" not in str(e):
                raise