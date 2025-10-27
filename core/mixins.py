# core/mixins.py (create this file in your project root)
from django.views.generic import ContextMixin

class AppNameMixin(ContextMixin):
    """Automatically adds app_name to template context"""
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Get app label from model if available
        if hasattr(self, 'model'):
            app_label = self.model._meta.app_label
        elif hasattr(self, 'object'):
            app_label = self.object._meta.app_label
        else:
            app_label = self.request.resolver_match.app_name.split(':')[0] if ':' in self.request.resolver_match.app_name else self.request.resolver_match.app_name
            
        context['app_name'] = app_label.capitalize()
        return context