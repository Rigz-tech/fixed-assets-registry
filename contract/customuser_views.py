# contracts/views.py
from io import BytesIO

import qrcode
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.files.base import ContentFile
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .customuser_forms import (
    CustomUserChangeForm,
    CustomUserCreationForm,
    UserProfileForm,
)
from .models import CustomUser

# CustomUser model is defined in models.py

class CustomUserListView(LoginRequiredMixin, ListView):
    model = CustomUser
    template_name = 'users/customuser/customuser_list.html'
    context_object_name = 'users'
    paginate_by = 20

    def get_queryset(self):
        queryset = super().get_queryset()
        user_type = self.request.GET.get('user_type')
        if user_type:
            queryset = queryset.filter(user_type=user_type)
        return queryset.order_by('-date_joined')

class CustomUserCreateView(LoginRequiredMixin, CreateView):
    model = CustomUser
    form_class = CustomUserCreationForm
    template_name = 'users/customuser/customuser_form.html'
    success_url = reverse_lazy('customuser_list')

class CustomUserDetailView(LoginRequiredMixin, DetailView):
    model = CustomUser
    template_name = 'users/customuser/customuser_detail.html'
    context_object_name = 'user'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.get_object()
        context['profile'] = user.get_profile
        return context

@login_required
def user_profile(request):
    user = request.user
    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated!')
            return redirect('user_profile')
    else:
        form = UserProfileForm(instance=user)
    
    return render(request, 'users/customuser/customuser_profile.html', {
        'form': form,
        'user': user
    })

class CustomUserUpdateView(LoginRequiredMixin, UpdateView):
    model = CustomUser
    form_class = UserProfileForm
    template_name = 'users/customuser/customuser_form.html'
    context_object_name = 'user_obj'
    
    def get_form_class(self):
        # Use different forms based on user permissions
        if self.request.user.is_superuser:
            return CustomUserChangeForm
        return UserProfileForm
    
    def get_success_url(self):
        # Redirect to the user's detail page after update
        return reverse('customuser:customuser_detail', kwargs={'pk': self.object.pk})
    
    def dispatch(self, request, *args, **kwargs):
        """Verify permissions before processing the request"""
        # Get the user we're trying to edit
        user_to_edit = self.get_object()
        
        # Only allow superusers or the user themselves to edit
        if not request.user.is_superuser and request.user != user_to_edit:
            return HttpResponseForbidden("You don't have permission to edit this profile")
        
        return super().dispatch(request, *args, **kwargs)
    
    def form_valid(self, form):
        """Handle successful form submission"""
        messages.success(self.request, 'Profile updated successfully')
        return super().form_valid(form)

def generate_qr_code(request, user_id):
    if request.method == 'POST':
        # Handle AJAX request
        try:
            user = get_object_or_404(CustomUser, pk=user_id)
            if not user.qr_code:
                success = user.generate_qr_code()
                if success:
                    user.save()
                    return JsonResponse({'success': True})
                else:
                    return JsonResponse({'success': False, 'error': 'Failed to generate QR code'})
            else:
                return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    else:
        # Handle regular GET request
        user = get_object_or_404(CustomUser, pk=user_id)
        if not user.qr_code:
            user.generate_qr_code()
            user.save()
        return redirect(user.get_absolute_url())

@login_required
def download_qr_code(request, user_id):
    user = get_object_or_404(CustomUser, pk=user_id)
    if not user.qr_code:
        user.generate_qr_code()
        user.save()
    
    response = HttpResponse(user.qr_code.read(), content_type='image/png')
    response['Content-Disposition'] = f'attachment; filename=qr_code_{user.username}.png'
    return response
