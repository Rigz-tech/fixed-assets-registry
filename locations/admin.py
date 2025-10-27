from django.contrib import admin

from .models import District, LLGWard, Province, Village


class DistrictInline(admin.TabularInline):
    model = District
    extra = 1

class ProvinceAdmin(admin.ModelAdmin):
    list_display = ('name', 'code')
    search_fields = ('name', 'code')
    inlines = [DistrictInline]

class LLGWardInline(admin.TabularInline):
    model = LLGWard
    extra = 1

class DistrictAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'province')
    list_filter = ('province',)
    search_fields = ('name', 'code')
    inlines = [LLGWardInline]

class VillageInline(admin.TabularInline):
    model = Village
    extra = 1

class LLGWardAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'district')
    list_filter = ('district__province', 'district')
    search_fields = ('name', 'code')
    inlines = [VillageInline]

class VillageAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'llg_ward')
    list_filter = ('llg_ward__district__province', 'llg_ward__district', 'llg_ward')
    search_fields = ('name', 'code')

admin.site.register(Province, ProvinceAdmin)
admin.site.register(District, DistrictAdmin)
admin.site.register(LLGWard, LLGWardAdmin)
admin.site.register(Village, VillageAdmin)