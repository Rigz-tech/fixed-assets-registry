# pharmacy/templatetags/pharmacy_tags.py
from django import template

register = template.Library()

@register.filter
def has_pharmacist_perms(user):
    return (hasattr(user, 'pharmacy_staff_profile') and 
            user.pharmacy_staff_profile.staff_type == 'PHARMACIST')