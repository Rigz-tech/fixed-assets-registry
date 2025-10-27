from django.forms import Select
from django.utils.safestring import mark_safe
from django.urls import reverse

class ForeignKeyWithAddLinkWidget(Select):
    template_name = 'widgets/foreign_key_with_add_link.html'

    def __init__(self, rel_model_name, add_url_name, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rel_model_name = rel_model_name
        self.add_url_name = add_url_name

    def render(self, name, value, attrs=None, renderer=None):
        output = super().render(name, value, attrs, renderer)
        
        # Get the current page URL as the 'next' parameter
        request = self.attrs['request']  # Assuming we pass the request in the form (via formfield_for_foreignkey)
        current_url = request.get_full_path()
        
        # Add the 'next' parameter to the add_url
        add_url = f'{reverse(self.add_url_name)}?next={current_url}'  # Append the 'next' parameter to the URL
        
        add_link = f'<a href="{add_url}" class="btn btn-primary btn-sm ml-2" target="_blank">Add {self.rel_model_name}</a>'
        
        return mark_safe(output + add_link)
