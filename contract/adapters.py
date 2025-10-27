from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.forms import SignupForm

from .customuser_forms import CustomSignupForm


class CustomAccountAdapter(DefaultAccountAdapter):
    """Custom adapter to use our custom signup form"""

    def get_signup_form_class(self, request):
        return CustomSignupForm
