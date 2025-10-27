from django import forms
from django.core.validators import MinValueValidator

from .models import (
    Bank,
    EquityAccount,  # Import the EquityAccount model
    Loan,
    Member,
    Repayment,
    SavingsAccount,
    SavingsTransaction,
)

FORM_INPUT = 'form-control'


class BankForm(forms.ModelForm):
    class Meta:
        model = Bank
        fields = ['name', 'code', 'swift_code', 'address', 'contact_number']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Bank Name'}),
            'code': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Bank Code'}),
            'swift_code': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'SWIFT Code'}),
            'address': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Bank Address', 'rows': 3}),
            'contact_number': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Contact Number'}),
        }


class MemberForm(forms.ModelForm):
    class Meta:
        model = Member
        fields = ['user', 'bank', 'phone', 'address', 'date_joined']
        widgets = {
            'user': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select User'}),
            'bank': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Bank'}),
            'phone': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Phone Number'}),
            'address': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Address', 'rows': 3}),
            'date_joined': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
        }


class SavingsAccountForm(forms.ModelForm):
    class Meta:
        model = SavingsAccount
        fields = ['member']  # Remove balance, it's automatically calculated
        widgets = {
            'member': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Member'}),
            # 'balance': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Balance'}), # Removed
        }


class EquityAccountForm(forms.ModelForm):
    class Meta:
        model = EquityAccount
        fields = ['member']  # Similar to SavingsAccount, exclude balance
        widgets = {
            'member': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Member'}),
        }


class SavingsTransactionForm(forms.ModelForm):
    class Meta:
        model = SavingsTransaction
        fields = ['account', 'equity_account', 'transaction_type', 'amount']
        widgets = {
            'account': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Savings Account'}),
            'equity_account': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Equity Account'}),
            'transaction_type': forms.Select(attrs={'class': FORM_INPUT}),
            'amount': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Transaction Amount'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        account = cleaned_data.get('account')
        equity_account = cleaned_data.get('equity_account')
        transaction_type = cleaned_data.get('transaction_type')

        if transaction_type in [SavingsTransaction.DEPOSIT, SavingsTransaction.WITHDRAWAL]:
            if not account:
                self.add_error('account', "Savings Account is required for Deposits and Withdrawals.")
            if equity_account:
                self.add_error('equity_account', "Equity Account should not be selected for Deposits and Withdrawals.")
        elif transaction_type in [SavingsTransaction.PRINCIPAL_DEPOSIT, SavingsTransaction.ADDED_EQUITY]:
            if not equity_account:
                self.add_error('equity_account', "Equity Account is required for Principal Deposits and Added Equity.")
            if account:
                self.add_error('account', "Savings Account should not be selected for Principal Deposits and Added Equity.")
        else:
            raise forms.ValidationError("Invalid transaction type.")

        return cleaned_data


class LoanForm(forms.ModelForm):
    class Meta:
        model = Loan
        fields = ['member', 'principal_amount', 'interest_rate', 'total_repayment', 'outstanding_balance', 'start_date', 'end_date', 'is_fully_paid']
        widgets = {
            'member': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Member'}),
            'principal_amount': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Principal Amount'}),
            'interest_rate': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Interest Rate (%)'}),
            'total_repayment': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Total Repayment'}),
            'outstanding_balance': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Outstanding Balance'}),
            'start_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'is_fully_paid': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class RepaymentForm(forms.ModelForm):
    class Meta:
        model = Repayment
        fields = ['loan', 'amount']
        widgets = {
            'loan': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Loan'}),
            'amount': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Repayment Amount'}),
        }
