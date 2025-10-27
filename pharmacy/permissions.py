# pharmacy/permissions.py
from rest_framework import permissions


class IsPharmacist(permissions.BasePermission):
    """Verify user is a pharmacist"""
    def has_permission(self, request, view):
        return (
            hasattr(request.user, 'pharmacy_staff_profile') and 
            request.user.pharmacy_staff_profile.staff_type == 'PHARMACIST'
        )

class IsPharmacistOrDoctor(permissions.BasePermission):
    """Verify user is either pharmacist or doctor"""
    def has_permission(self, request, view):
        return (
            hasattr(request.user, 'pharmacy_staff_profile') and 
            request.user.pharmacy_staff_profile.staff_type in ['PHARMACIST', 'DOCTOR']
        )

class IsPrescriptionOwner(permissions.BasePermission):
    """Verify user is the prescriber or has dispensing privileges"""
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        return (
            obj.prescriber == request.user.pharmacy_staff_profile or
            IsPharmacist().has_permission(request, view)
        )