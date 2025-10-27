# context_processors.py
from django.apps import apps

def app_name(request):
    if hasattr(request, 'resolver_match') and request.resolver_match:
        # Handle both namespaced and non-namespaced apps
        app_name = request.resolver_match.app_name
        if app_name:
            try:
                # Get the base app name (last part if namespaced)
                app_label = app_name.split('.')[-1]
                app_config = apps.get_app_config(app_label)
                return {'app_name': app_config.verbose_name}
            except LookupError:
                pass
    return {'app_name': 'CIC PORTAL'}  # Default fallback