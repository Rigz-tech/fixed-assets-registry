from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .forms import CustomUserChangeForm, CustomUserCreationForm
from .models import (
    CoffeeExport,
    Contract,
    ContractID,
    Country,
    CustomUser,
    Exporter,
    QcVerifiedContract,
    QualityControl,
    WorldMajorRegion,
    WorldSubRegion,
)

# Register your models here.
admin.site.register(Exporter)
admin.site.register(Contract)
admin.site.register(WorldMajorRegion)
admin.site.register(WorldSubRegion)
admin.site.register(Country)
# admin.site.register(ContractID)
admin.site.register(QualityControl)


class CustomUserAdmin(UserAdmin):
    add_form = CustomUserCreationForm
    form = CustomUserChangeForm
    model = CustomUser
    list_display = ['username', 'email', 'first_name', 'last_name', 'is_staff']
    fieldsets = UserAdmin.fieldsets + (
        (None, {'fields': ('avatar', 'background_image')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (None, {'fields': ('avatar', 'background_image')}),
    )

admin.site.register(CustomUser, CustomUserAdmin)


@admin.register(ContractID)
class ContractIDAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'country', 'status', 'created')
    list_filter = ('country', 'status')
    search_fields = ('exporter__exporter_name', 'country__name')

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(exporter__user=request.user)

    def has_change_permission(self, request, obj=None):
        if not obj:
            return True
        return request.user.is_superuser or obj.is_owner(request.user)

    def has_delete_permission(self, request, obj=None):
        if not obj:
            return True
        return request.user.is_superuser or obj.is_owner(request.user)


@admin.register(CoffeeExport)
class CoffeeExportAdmin(admin.ModelAdmin):
    list_display = ['contract_id', 'exporter', 'proforma_type', 'status', 'date_of_contract']
    list_filter = ['proforma_type', 'status', 'exporter']
    search_fields = ['contract_id', 'exporter__exporter_name', 'buyer']

'''
@admin.register(QcVerifiedContract)
class CoffeeExportAdmin(admin.ModelAdmin):
    list_display = ['contract_id', 'exporter', 'proforma_type', 'status', 'date_of_contract']
    list_filter = ['proforma_type', 'status', 'exporter']
    search_fields = ['contract_id', 'exporter__exporter_name', 'buyer']
'''

@admin.register(QcVerifiedContract)
class QcVerifiedContractAdmin(admin.ModelAdmin):
    list_display = ('contract_id', 'exporter', 'country', 'coffee_grade', 'quantity_in_bags', 'fob_price_pgk', 'status')
    list_filter = ('status', 'coffee_grade', 'country', 'shipment_mode')
    search_fields = ('contract_id', 'exporter__name', 'buyer')