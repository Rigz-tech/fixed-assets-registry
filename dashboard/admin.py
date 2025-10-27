from django.contrib import admin

from .models import DashboardCache, DashboardConfiguration


@admin.register(DashboardCache)
class DashboardCacheAdmin(admin.ModelAdmin):
    list_display = ('cache_key', 'last_updated', 'expires_at')
    search_fields = ('cache_key',)
    list_filter = ('last_updated',)

@admin.register(DashboardConfiguration)
class DashboardConfigurationAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active')
    search_fields = ('name',)
    list_editable = ('is_active',)