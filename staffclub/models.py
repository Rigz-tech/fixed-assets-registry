import secrets
import string
from datetime import timezone

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

User = settings.AUTH_USER_MODEL


class Bank(models.Model):
    """Model to store commercial bank details."""
    name = models.CharField(max_length=100, unique=True, verbose_name=_("Bank Name"))
    code = models.CharField(max_length=10, unique=True, verbose_name=_("Bank Code"))  # Example: 'GTB', 'ZEN', etc.
    swift_code = models.CharField(max_length=20, blank=True, null=True, verbose_name=_("SWIFT Code"))
    address = models.TextField(blank=True, null=True, verbose_name=_("Bank Address"))
    contact_number = models.CharField(max_length=15, blank=True, null=True, verbose_name=_("Contact Number"))

    class Meta:
        verbose_name = _("Bank")
        verbose_name_plural = _("Banks")
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.code})"


class Member(models.Model):
    """Model representing a club member."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="member_profile")
    bank = models.ForeignKey(Bank, on_delete=models.SET_NULL, null=True, blank=True, related_name="members")
    phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    date_joined = models.DateField(default=timezone.now)

    class Meta:
        ordering = ["-date_joined"]

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class SavingsAccount(models.Model):
    """Model representing a member's savings account (for deposits and withdrawals)."""
    member = models.OneToOneField("Member", on_delete=models.CASCADE, related_name="savings_account")
    balance = models.DecimalField(
        max_digits=10, decimal_places=2, default=0.00,
        validators=[MinValueValidator(0.00)]
    )

    class Meta:
        verbose_name = _("Savings Account")
        verbose_name_plural = _("Savings Accounts")

    def __str__(self):
        return f"{self.member.user.username} - Savings Balance: {self.balance}"

    def update_balance(self, amount, transaction_type):
        """Updates the account balance based on the transaction type (deposit or withdrawal)."""
        if transaction_type == SavingsTransaction.DEPOSIT:
            self.balance += amount
        elif transaction_type == SavingsTransaction.WITHDRAWAL:
            self.balance -= amount
        else:
            raise ValueError("Invalid transaction type for Savings Account")
        self.save()


class EquityAccount(models.Model):
    """Model representing a member's equity account (for principal deposits and added equity)."""
    member = models.OneToOneField("Member", on_delete=models.CASCADE, related_name="equity_account")
    balance = models.DecimalField(
        max_digits=10, decimal_places=2, default=0.00,
        validators=[MinValueValidator(0.00)]
    )

    class Meta:
        verbose_name = _("Equity Account")
        verbose_name_plural = _("Equity Accounts")

    def __str__(self):
        return f"{self.member.user.username} - Equity Balance: {self.balance}"

    def update_balance(self, amount, transaction_type):
        """Updates the equity account balance based on the transaction type (principal or added equity)."""
        if transaction_type in [SavingsTransaction.PRINCIPAL_DEPOSIT, SavingsTransaction.ADDED_EQUITY]:
            self.balance += amount
        else:
            raise ValueError("Invalid transaction type for Equity Account")
        self.save()


class SavingsTransaction(models.Model):
    """Model for transactions related to savings and equity accounts."""

    DEPOSIT = 'deposit'
    WITHDRAWAL = 'withdrawal'
    PRINCIPAL_DEPOSIT = 'principal_deposit'
    ADDED_EQUITY = 'added_equity'

    TRANSACTION_TYPES = [
        (DEPOSIT, 'Deposit'),
        (WITHDRAWAL, 'Withdrawal'),
        (PRINCIPAL_DEPOSIT, 'Principal Deposit'),
        (ADDED_EQUITY, 'Added Equity'),
    ]

    account = models.ForeignKey(SavingsAccount, on_delete=models.CASCADE, related_name="transactions", blank=True, null=True)
    equity_account = models.ForeignKey(EquityAccount, on_delete=models.CASCADE, related_name="equity_transactions", blank=True, null=True)
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES)
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.get_transaction_type_display()} of {self.amount} on {self.timestamp}"

    def save(self, *args, **kwargs):
        """Override the save method to update the relevant account balance."""
        super().save(*args, **kwargs)
        if self.transaction_type in [self.DEPOSIT, self.WITHDRAWAL]:
            if self.account:
                self.account.update_balance(self.amount, self.transaction_type)
            else:
                raise ValueError("Savings Account required for Deposit or Withdrawal")
        elif self.transaction_type in [self.PRINCIPAL_DEPOSIT, self.ADDED_EQUITY]:
            if self.equity_account:
                self.equity_account.update_balance(self.amount, self.transaction_type)
            else:
                raise ValueError("Equity Account required for Principal Deposit or Added Equity")
        else:
            raise ValueError("Invalid transaction type")


class Loan(models.Model):
    """Model representing a loan taken by a member."""
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="loans")
    principal_amount = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )
    interest_rate = models.FloatField(help_text="Interest rate in percentage", validators=[MinValueValidator(0.0)])
    total_repayment = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True,
        validators=[MinValueValidator(0.01)]
    )
    outstanding_balance = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True,
        validators=[MinValueValidator(0.00)]
    )
    start_date = models.DateField(default=timezone.now)
    end_date = models.DateField()
    is_fully_paid = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]

    def save(self, *args, **kwargs):
        if self.total_repayment is None:
            self.total_repayment = round(self.principal_amount * (1 + self.interest_rate / 100), 2)
        if self.outstanding_balance is None:
            self.outstanding_balance = self.total_repayment
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Loan for {self.member.user.username} - Outstanding: {self.outstanding_balance}"


class Repayment(models.Model):
    """Model for tracking loan repayments."""
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="repayments")
    amount = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def save(self, *args, **kwargs):
        if self.loan.outstanding_balance is not None:
            self.loan.outstanding_balance = max(self.loan.outstanding_balance - self.amount, 0)
            self.loan.is_fully_paid = self.loan.outstanding_balance == 0
            self.loan.save()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Repayment of {self.amount} for {self.loan.member.user.username}"
