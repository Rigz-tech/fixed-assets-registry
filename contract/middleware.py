from django.shortcuts import redirect
from django.urls import reverse

class ExporterRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and hasattr(request.user, 'exporter'):
            return self.get_response(request)
        elif request.path.startswith('/exporter/'):  # Adjust this path as needed
            return redirect(reverse('account_login'))  # Redirect to allauth login page
        return self.get_response(request)