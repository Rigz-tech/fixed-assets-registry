from allauth.account.forms import SignupForm
from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

# CustomUser model is defined in models.py
User = get_user_model()

class CustomSignupForm(SignupForm):
    """Custom signup form that includes additional user fields"""

    first_name = forms.CharField(
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Last Name'})
    )
    phone_number = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Phone Number'})
    )
    user_type = forms.ChoiceField(
        choices=User.UserType.choices,
        initial=User.UserType.GUEST,
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    gender = forms.ChoiceField(
        choices=User.Gender.choices,
        required=False,
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    date_of_birth = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'})
    )

    def save(self, request):
        """Save the user with custom fields"""
        user = super().save(request)

        # Update the user with additional fields
        user.first_name = self.cleaned_data.get('first_name', '')
        user.last_name = self.cleaned_data.get('last_name', '')
        user.phone_number = self.cleaned_data.get('phone_number', '')
        user.user_type = self.cleaned_data.get('user_type', User.UserType.GUEST)
        user.gender = self.cleaned_data.get('gender', '')
        user.date_of_birth = self.cleaned_data.get('date_of_birth')

        user.save()
        return user

    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name', 'phone_number', 'user_type', 'gender', 'date_of_birth')


class CustomUserChangeForm(UserChangeForm):
    """Custom user change form for admin interface"""

    class Meta:
        model = User
        fields = '__all__'


class CustomUserCreationForm(UserCreationForm):
    """Custom user creation form for admin interface"""

    class Meta:
        model = User
        fields = '__all__'


class UserProfileForm(forms.ModelForm):
    """Form for user profile editing"""

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'phone_number', 'gender', 'date_of_birth')
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'gender': forms.Select(attrs={'class': 'form-control'}),
            'date_of_birth': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }
