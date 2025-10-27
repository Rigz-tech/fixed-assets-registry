import logging
from datetime import datetime, timedelta
from urllib import request

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UserPassesTestMixin,
)
from django.contrib.messages.views import SuccessMessageMixin
from django.core.mail import EmailMultiAlternatives, send_mail
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Avg, Count, Max, Min, Q, Sum
from django.db.models.functions import TruncMonth
from django.forms import Form
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template, render_to_string
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View  # Test
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    RedirectView,
    TemplateView,
    UpdateView,
)
from django_filters.views import FilterView
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from contract.models import CustomUser

from .forms import (
    BankForm,
    EquityAccountForm,
    LoanForm,
    MemberForm,
    RepaymentForm,
)
from .models import Bank, EquityAccount, Loan, Member, Repayment


@login_required(login_url='login')
def index(request):
    # Initialize forms
    equity_form = EquityAccountForm()
    member_form = MemberForm()  # Initialize the MemberForm()
    loan_form = LoanForm()
    repayment_form = RepaymentForm()
    bank_form = BankForm() # Initialize the BankForm()

    if request.method == 'POST':
        form_type = request.POST.get('form_type')

        # Determine which form to process based on form_type
        if form_type == 'member':
            principal_form = MemberForm(request.POST, request.FILES)
            if principal_form.is_valid():
                principal_form.save()
                return JsonResponse({'success': True, 'message': 'SUCCESS! Financial Member saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': principal_form.errors})

        elif form_type == 'equity':
            equity_form = EquityAccountForm(request.POST, request.FILES)
            if equity_form.is_valid():
                equity_form.save()
                return JsonResponse({'success': True, 'message': 'Equity saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': equity_form.errors})
            
        elif form_type == 'bank':
            bank_form = BankForm(request.POST, request.FILES)
            if bank_form.is_valid():
                bank_form.save()
                return JsonResponse({'success': True, 'message': 'Bank saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': bank_form.errors})

        elif form_type == 'loan':
            loan_form = LoanForm(request.POST, request.FILES)
            if loan_form.is_valid():
                loan_form.save()
                return JsonResponse({'success': True, 'message': 'Loan saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': loan_form.errors})

        elif form_type == 'repayment':
            repayment_form = RepaymentForm(request.POST, request.FILES)
            if repayment_form.is_valid():
                repayment_form.save()
                return JsonResponse({'success': True, 'message': 'Major Region saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': repayment_form.errors})

        else:
            return JsonResponse({'success': False, 'message': 'Invalid form type'})

    # Render the index page with all forms
    context = {
        'equity_form': equity_form,
        'member_form': member_form,
        'loan_form': loan_form,
        'repayment_form': repayment_form,
        'bank_form': bank_form,
    }
    return render(request, "staffclub/index.html", context)


logger = logging.getLogger(__name__)


class MemberListView(LoginRequiredMixin, ListView):
    model = Member
    template_name = 'members/member_list.html'
    context_object_name = 'members'

class MemberDetailView(LoginRequiredMixin, DetailView):
    model = Member
    template_name = 'members/member_detail.html'

class MemberCreateView(LoginRequiredMixin, CreateView):
    model = Member
    form_class = MemberForm
    template_name = 'members/member_form.html'
    success_url = reverse_lazy('member_list')

class MemberUpdateView(LoginRequiredMixin, UpdateView):
    model = Member
    form_class = MemberForm
    template_name = 'members/member_form.html'
    success_url = reverse_lazy('member_list')

class MemberDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Member
    template_name = 'members/member_confirm_delete.html'
    success_url = reverse_lazy('member_list')

    def test_func(self):
        return self.request.user.is_superuser or getattr(self.request.user, 'user_type', None) == 'HOD'

class AddedEquityListView(LoginRequiredMixin, ListView):
    model = EquityAccount
    template_name = 'addequities/addequity_list.html'
    context_object_name = 'addequities'

class AddedEquityDetailView(LoginRequiredMixin, DetailView):
    model = EquityAccount
    template_name = 'addequities/addequity_detail.html'

class AddedEquityCreateView(LoginRequiredMixin, CreateView):
    model = EquityAccount
    form_class = EquityAccountForm
    template_name = 'addequities/addequity_form.html'
    success_url = reverse_lazy('addequity_list')

class AddedEquityUpdateView(LoginRequiredMixin, UpdateView):
    model = EquityAccount
    form_class = EquityAccountForm
    template_name = 'addequities/addequity_form.html'
    success_url = reverse_lazy('addequity_list')

class AddedEquityDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = EquityAccount
    template_name = 'addequities/addequity_confirm_delete.html'
    success_url = reverse_lazy('addequity_list')

    def test_func(self):
        return self.request.user.is_superuser or getattr(self.request.user, 'user_type', None) == 'HOD'


class LoanListView(LoginRequiredMixin, ListView):
    model = Loan
    template_name = 'loans/loan_list.html'
    context_object_name = 'loans'

class LoanDetailView(LoginRequiredMixin, DetailView):
    model = Loan
    template_name = 'loans/loan_detail.html'

class LoanCreateView(LoginRequiredMixin, CreateView):
    model = Loan
    form_class = LoanForm
    template_name = 'loans/loan_form.html'
    success_url = reverse_lazy('loan_list')

class LoanUpdateView(LoginRequiredMixin, UpdateView):
    model = Loan
    form_class = LoanForm
    template_name = 'loans/loan_form.html'
    success_url = reverse_lazy('loan_list')

class LoanDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Loan
    template_name = 'loans/loan_confirm_delete.html'
    success_url = reverse_lazy('loan_list')

    def test_func(self):
        return self.request.user.is_superuser or getattr(self.request.user, 'user_type', None) == 'HOD'

class RepaymentListView(LoginRequiredMixin, ListView):
    model = Repayment
    template_name = 'repayments/repayment_list.html'
    context_object_name = 'repayments'

class RepaymentDetailView(LoginRequiredMixin, DetailView):
    model = Repayment
    template_name = 'repayments/repayment_detail.html'

class RepaymentCreateView(LoginRequiredMixin, CreateView):
    model = Repayment
    form_class = RepaymentForm
    template_name = 'repayments/repayment_form.html'
    success_url = reverse_lazy('repayment_list')

class RepaymentUpdateView(LoginRequiredMixin, UpdateView):
    model = Repayment
    form_class = RepaymentForm
    template_name = 'repayments/repayment_form.html'
    success_url = reverse_lazy('repayment_list')

class RepaymentDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Repayment
    template_name = 'repayments/repayment_confirm_delete.html'
    success_url = reverse_lazy('repayment_list')

    def test_func(self):
        return self.request.user.is_superuser or getattr(self.request.user, 'user_type', None) == 'HOD'


class BankListView(LoginRequiredMixin, ListView):
    model = Bank
    template_name = 'repayments/repayment_list.html'
    context_object_name = 'repayments'

class BankDetailView(LoginRequiredMixin, DetailView):
    model = Bank
    template_name = 'repayments/repayment_detail.html'

class BankCreateView(LoginRequiredMixin, CreateView):
    model = Bank
    form_class = BankForm
    template_name = 'repayments/repayment_form.html'
    success_url = reverse_lazy('repayment_list')

class BankUpdateView(LoginRequiredMixin, UpdateView):
    model = Bank
    form_class = BankForm
    template_name = 'repayments/repayment_form.html'
    success_url = reverse_lazy('repayment_list')

class BankDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Bank
    template_name = 'repayments/repayment_confirm_delete.html'
    success_url = reverse_lazy('repayment_list')

    def test_func(self):
        return self.request.user.is_superuser or getattr(self.request.user, 'user_type', None) == 'HOD'