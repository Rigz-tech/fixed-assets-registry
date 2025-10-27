from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (  # Jobs, Student, Product
    CoffeeGrowerProfile,
    District,
    Province,
    Region,
    Village,
    Ward,
)

# Register your models here.
'''
class UserModel(UserAdmin):
    pass
'''

admin.site.site_header = 'My e-Solutionz Admin'
admin.site.site_title = 'My e-Solutionz Admin'


admin.site.register(Region)
admin.site.register(Province)
admin.site.register(District, exclude=['slug'])
admin.site.register(Ward, exclude=['slug'])
admin.site.register(Village, exclude=['slug'])
# admin.site.register(CoffeeGrowerProfile, exclude=['name', 'slug', 'qr_code', 'address', 'age', 'greenbean_bags_per_annum'])
'''
admin.site.register(Jobs)
admin.site.register(Student)
admin.site.register(Product)
'''


@admin.register(CoffeeGrowerProfile)
class MyModelAdmin(admin.ModelAdmin):
    exclude=['name', 'slug', 'qr_code', 'address', 'age', 'greenbean_bags_per_annum']
    list_display = ('name', 'id', 'address')

