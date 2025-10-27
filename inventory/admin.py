from django.contrib import admin

from .models import (
    BidItem,
    Category,
    InventoryItem,
    Location,
    Office,
    Program,
    Supplier,
    Tender,
    TenderBid,
    Unit,
)

admin.site.register(InventoryItem)
admin.site.register(Category)
admin.site.register(Program)
admin.site.register(Office)
admin.site.register(Supplier)
admin.site.register(Unit)
admin.site.register(Location)
admin.site.register(Tender)
admin.site.register(TenderBid)
admin.site.register(BidItem)
