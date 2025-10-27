import csv
import datetime
import io
import os
import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unicodedata import category

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import models
from django.db.models import Avg, Count, F, Max, Min, Q, Sum  # Added F
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from weasyprint import CSS, HTML
from weasyprint.text.fonts import FontConfiguration

from core.settings import LOW_QUANTITY
from inventory.models import VehicleMaintenance

from .forms import (
    # Add new forms
    BidItemForm,
    BulkTenderAssignmentForm,
    BulkTransactionForm,
    CategoryForm,
    InventoryItemForm,
    InventorySearchForm,
    InventoryTransactionForm,
    ItemTenderEligibilityForm,
    ItemTenderStatusForm,
    LocationForm,
    OfficeForm,
    ProgramForm,
    QuickTenderCreateForm,
    SupplierForm,
    TenderAwardForm,
    TenderBidForm,
    TenderForm,
    TenderItemAssignmentForm,
    TenderSearchForm,
    TransactionSearchForm,
    UnitForm,
    UserRegisterForm,
)
from .models import (
    # Add new models
    BidItem,
    Category,
    InventoryHistory,
    InventoryItem,
    InventoryTransaction,
    Location,
    Notification,
    Office,
    OfficerChecklist,
    Program,
    Supplier,
    Tender,
    TenderBid,
    Unit,
    get_user_model,
)


def export_inventory_pdf(request):
    # Ensure user is logged in
    if not request.user.is_authenticated:
        return HttpResponse('Unauthorized', status=401)
    
    # Get filtered items using the same logic as your ListView
    queryset = InventoryItem.objects.filter(user=request.user, is_deleted=False)\
        .select_related('category', 'supplier', 'location', 'unit', 'program', 'office', 'tender')
    
    # Apply the same filters as in your ListView
    search_query = request.GET.get('q', '').strip()
    if search_query:
        queryset = queryset.filter(
            Q(name__icontains=search_query) |
            Q(sku__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(vehicle_registration__icontains=search_query) |
            Q(officer__icontains=search_query) |
            Q(category__name__icontains=search_query) |
            Q(supplier__name__icontains=search_query) |
            Q(location__name__icontains=search_query) |
            Q(program__name__icontains=search_query) |
            Q(office__name__icontains=search_query)
        )
    
    # Filter by category
    category_filter = request.GET.get('category', '')
    if category_filter:
        queryset = queryset.filter(category__id=category_filter)
    
    # Filter by supplier
    supplier_filter = request.GET.get('supplier', '')
    if supplier_filter:
        queryset = queryset.filter(supplier__id=supplier_filter)
    
    # Filter by location
    location_filter = request.GET.get('location', '')
    if location_filter:
        queryset = queryset.filter(location__id=location_filter)
    
    # Filter by program
    program_filter = request.GET.get('program', '')
    if program_filter:
        queryset = queryset.filter(program__id=program_filter)
    
    # Filter by office
    office_filter = request.GET.get('office', '')
    if office_filter:
        queryset = queryset.filter(office__id=office_filter)
    
    # Filter by tender status
    tender_status_filter = request.GET.get('tender_status', '')
    if tender_status_filter:
        queryset = queryset.filter(tender_status=tender_status_filter)
    
    # Filter by stock status
    stock_status = request.GET.get('stock_status', '')
    if stock_status:
        if stock_status == 'low':
            queryset = queryset.filter(quantity__lte=F('reorder_level'))
        elif stock_status == 'out':
            queryset = queryset.filter(quantity=0)
        elif stock_status == 'in_stock':
            queryset = queryset.filter(quantity__gt=0)
    
    # Filter by price range
    min_price = request.GET.get('min_price', '')
    max_price = request.GET.get('max_price', '')
    if min_price and min_price != '':
        try:
            queryset = queryset.filter(cost_price__gte=float(min_price))
        except (ValueError, TypeError):
            pass
    if max_price and max_price != '':
        try:
            queryset = queryset.filter(cost_price__lte=float(max_price))
        except (ValueError, TypeError):
            pass
    
    # Sort functionality
    sort_by = request.GET.get('sort_by', '')
    if sort_by:
        if sort_by == 'name_asc':
            queryset = queryset.order_by('name')
        elif sort_by == 'name_desc':
            queryset = queryset.order_by('-name')
        elif sort_by == 'quantity_asc':
            queryset = queryset.order_by('quantity')
        elif sort_by == 'quantity_desc':
            queryset = queryset.order_by('-quantity')
        elif sort_by == 'price_asc':
            queryset = queryset.order_by('cost_price')
        elif sort_by == 'price_desc':
            queryset = queryset.order_by('-cost_price')
        elif sort_by == 'date_asc':
            queryset = queryset.order_by('date_created')
        elif sort_by == 'date_desc':
            queryset = queryset.order_by('-date_created')
        elif sort_by == 'sku_asc':
            queryset = queryset.order_by('sku')
        elif sort_by == 'sku_desc':
            queryset = queryset.order_by('-sku')
    else:
        # Default ordering
        queryset = queryset.order_by('-date_created')
    
    # Create PDF with better margins
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4, 
        rightMargin=20, 
        leftMargin=20, 
        topMargin=40, 
        bottomMargin=30
    )
    
    elements = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        spaceAfter=12,
        alignment=1,  # Center
        textColor=colors.HexColor('#1e40af'),  # Blue-700
        fontName='Helvetica-Bold'
    )
    
    subtitle_style = ParagraphStyle(
        'CustomSubtitle',
        parent=styles['Heading2'],
        fontSize=12,
        spaceAfter=20,
        alignment=1,
        textColor=colors.HexColor('#4b5563'),  # Gray-600
        fontName='Helvetica'
    )
    
    header_style = ParagraphStyle(
        'CustomHeader',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.white,
        fontName='Helvetica-Bold',
        alignment=1
    )
    
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.black,
        fontName='Helvetica',
        alignment=1
    )
    
    footer_style = ParagraphStyle(
        'CustomFooter',
        parent=styles['Normal'],
        fontSize=7,
        textColor=colors.grey,
        alignment=1
    )
    
    # Header with company info
    def add_header(canvas, doc):
        canvas.saveState()
        
        # Company header
        canvas.setFont('Helvetica-Bold', 16)
        canvas.setFillColor(colors.HexColor('#1e40af'))  # Blue-700
        canvas.drawString(40, 800, "INVENTORY CATALOG")
        
        canvas.setFont('Helvetica', 9)
        canvas.setFillColor(colors.HexColor('#6b7280'))  # Gray-500
        canvas.drawString(40, 785, "Comprehensive Asset Management System")
        
        # Page number
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(570, 785, f"Page {doc.page}")
        
        # Separator line
        canvas.setStrokeColor(colors.HexColor('#e5e7eb'))  # Gray-200
        canvas.setLineWidth(0.5)
        canvas.line(40, 780, 555, 780)
        
        canvas.restoreState()
    
    # Main title
    title = Paragraph("INVENTORY CATALOG REPORT", title_style)
    elements.append(title)
    
    # Generation info
    date_str = datetime.now().strftime("%B %d, %Y at %H:%M:%S")
    user_info = f"Generated by: {request.user.get_full_name() or request.user.username}"
    
    info_style = ParagraphStyle(
        'InfoStyle',
        parent=styles['Normal'],
        fontSize=9,
        textColor=colors.HexColor('#6b7280'),
        alignment=1,
        spaceAfter=15
    )
    
    date_text = Paragraph(f"Generated on: {date_str}", info_style)
    user_text = Paragraph(user_info, info_style)
    elements.append(date_text)
    elements.append(user_text)
    
    # Filter information section
    filter_info = []
    if search_query:
        filter_info.append(f"<b>Search:</b> {search_query}")
    if category_filter:
        try:
            category = Category.objects.get(id=category_filter)
            filter_info.append(f"<b>Category:</b> {category.name}")
        except Category.DoesNotExist:
            pass
    if supplier_filter:
        try:
            supplier = Supplier.objects.get(id=supplier_filter)
            filter_info.append(f"<b>Supplier:</b> {supplier.name}")
        except Supplier.DoesNotExist:
            pass
    if location_filter:
        try:
            location = Location.objects.get(id=location_filter)
            filter_info.append(f"<b>Location:</b> {location.name}")
        except Location.DoesNotExist:
            pass
    if tender_status_filter:
        status_map = dict(InventoryItem.TENDER_STATUS_CHOICES)
        filter_info.append(f"<b>Tender Status:</b> {status_map.get(tender_status_filter, tender_status_filter)}")
    if stock_status:
        status_map = {'low': 'Low Stock', 'in_stock': 'In Stock', 'out': 'Out of Stock'}
        filter_info.append(f"<b>Stock Status:</b> {status_map.get(stock_status, stock_status)}")
    
    if filter_info:
        filter_box_style = ParagraphStyle(
            'FilterBox',
            parent=styles['Normal'],
            fontSize=8,
            textColor=colors.HexColor('#1f2937'),
            backColor=colors.HexColor('#f3f4f6'),
            borderPadding=8,
            borderColor=colors.HexColor('#d1d5db'),
            borderWidth=1,
            spaceAfter=20
        )
        filter_text = Paragraph("<b>Active Filters:</b> " + " • ".join(filter_info), filter_box_style)
        elements.append(filter_text)
    
    elements.append(Spacer(1, 15))
    
    # Prepare table data - Optimized for better readability
    table_data = [
        [
            Paragraph('Item Name', header_style),
            Paragraph('SKU', header_style),
            Paragraph('Category', header_style),
            Paragraph('Qty', header_style),
            Paragraph('Unit', header_style),
            Paragraph('Cost Price', header_style),
            Paragraph('Stock Status', header_style),
            Paragraph('Location', header_style),
        ]
    ]

    # Color coding for stock status
    def get_stock_status_style(status, quantity, reorder_level):
        if quantity == 0:
            return colors.HexColor('#ef4444')  # Red for out of stock
        elif quantity <= reorder_level:
            return colors.HexColor('#f59e0b')  # Amber for low stock
        else:
            return colors.HexColor('#10b981')  # Green for in stock

    for item in queryset:
        # Determine stock status with color coding
        if item.quantity == 0:
            stock_status = "Out of Stock"
            status_color = colors.HexColor('#ef4444')
        elif item.quantity <= item.reorder_level:
            stock_status = "Low Stock"
            status_color = colors.HexColor('#f59e0b')
        else:
            stock_status = "In Stock"
            status_color = colors.HexColor('#10b981')
        
        # Format prices
        cost_price = f"${item.cost_price:,.2f}" if item.cost_price else "-"
        
        table_data.append([
            Paragraph(item.name[:30] + ('...' if len(item.name) > 30 else ''), normal_style),
            Paragraph(item.sku or '-', normal_style),
            Paragraph(item.category.name if item.category else '-', normal_style),
            Paragraph(str(item.quantity), normal_style),
            Paragraph(item.unit.abbreviation if item.unit else '-', normal_style),
            Paragraph(cost_price, normal_style),
            Paragraph(stock_status, normal_style),
            Paragraph(item.location.name if item.location else '-', normal_style),
        ])
    
    if len(table_data) == 1:  # Only headers, no data
        no_data_style = ParagraphStyle(
            'NoData',
            parent=styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#6b7280'),
            alignment=1,
            spaceAfter=20
        )
        no_data = Paragraph("No inventory items found matching your criteria.", no_data_style)
        elements.append(no_data)
        
        # Add suggestion
        suggestion_style = ParagraphStyle(
            'Suggestion',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#9ca3af'),
            alignment=1
        )
        suggestion = Paragraph("Try adjusting your filters or search criteria.", suggestion_style)
        elements.append(suggestion)
    else:
        # Create table with professional styling
        table = Table(table_data, repeatRows=1, colWidths=[80, 50, 60, 30, 30, 50, 50, 60])
        table.setStyle(TableStyle([
            # Header styling
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e40af')),  # Blue header
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('TOPPADDING', (0, 0), (-1, 0), 8),
            
            # Body styling
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 1), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
        ]))
        
        # Alternating row colors
        for i in range(1, len(table_data)):
            if i % 2 == 0:
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f8fafc'))  # Very light blue
                ]))
        
        elements.append(table)
        elements.append(Spacer(1, 15))
        
        # Comprehensive summary section
        summary_style = ParagraphStyle(
            'Summary',
            parent=styles['Normal'],
            fontSize=9,
            textColor=colors.HexColor('#374151'),
            alignment=0,
            leftIndent=10
        )
        
        total_items = len(table_data) - 1
        total_value = sum(item.cost_price * item.quantity for item in queryset if item.cost_price)
        
        status_counts = {
            'In Stock': sum(1 for item in queryset if item.quantity > item.reorder_level),
            'Low Stock': sum(1 for item in queryset if 0 < item.quantity <= item.reorder_level),
            'Out of Stock': sum(1 for item in queryset if item.quantity == 0)
        }
        
        tender_counts = {
            'On Tender': sum(1 for item in queryset if item.tender_status == 'on_tender'),
            'Sold via Tender': sum(1 for item in queryset if item.tender_status == 'sold'),
            'Not on Tender': sum(1 for item in queryset if item.tender_status in ['not_on_tender', ''])
        }
        
        # Summary box
        summary_data = [
            ["SUMMARY STATISTICS", ""],
            [f"Total Items: {total_items}", f"Total Inventory Value: ${total_value:,.2f}"],
            [f"In Stock: {status_counts['In Stock']}", f"Low Stock: {status_counts['Low Stock']}"],
            [f"Out of Stock: {status_counts['Out of Stock']}", f"On Tender: {tender_counts['On Tender']}"],
        ]
        
        summary_table = Table(summary_data, colWidths=[200, 200])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e40af')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8fafc')),
        ]))
        
        elements.append(summary_table)
    
    # Footer with page count
    elements.append(Spacer(1, 20))
    footer_text = f"Confidential Inventory Report - {datetime.now().strftime('%Y-%m-%d')}"
    footer = Paragraph(footer_text, footer_style)
    elements.append(footer)
    
    # Build PDF with custom header
    doc.build(elements, onFirstPage=add_header, onLaterPages=add_header)
    
    # Get PDF value from buffer
    pdf = buffer.getvalue()
    buffer.close()
    
    # Create HTTP response
    filename = f"Inventory_Catalog_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response.write(pdf)
    
    return response


class InventoryCatalogView(ListView):
    model = InventoryItem
    template_name = 'inventory/reports/catalog/inventory_catalog.html'
    context_object_name = 'inventory_items'
    paginate_by = 50

    def get_queryset(self):
        # Your existing queryset logic from previous implementation
        queryset = InventoryItem.objects.filter(
            user=self.request.user, 
            is_deleted=False
        ).select_related(
            'category', 'supplier', 'location', 'unit', 
            'program', 'office', 'tender'
        )
        
        # Apply all the same filters as before
        search_query = self.request.GET.get('q', '').strip()
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query) |
                Q(sku__icontains=search_query) |
                Q(description__icontains=search_query) |
                Q(vehicle_registration__icontains=search_query) |
                Q(officer__icontains=search_query) |
                Q(category__name__icontains=search_query) |
                Q(supplier__name__icontains=search_query) |
                Q(location__name__icontains=search_query) |
                Q(program__name__icontains=search_query) |
                Q(office__name__icontains=search_query)
            )
        
        # Apply other filters (same as PDF function)
        category_filter = self.request.GET.get('category', '')
        if category_filter:
            queryset = queryset.filter(category__id=category_filter)
        
        supplier_filter = self.request.GET.get('supplier', '')
        if supplier_filter:
            queryset = queryset.filter(supplier__id=supplier_filter)
        
        location_filter = self.request.GET.get('location', '')
        if location_filter:
            queryset = queryset.filter(location__id=location_filter)
        
        program_filter = self.request.GET.get('program', '')
        if program_filter:
            queryset = queryset.filter(program__id=program_filter)
        
        office_filter = self.request.GET.get('office', '')
        if office_filter:
            queryset = queryset.filter(office__id=office_filter)
        
        tender_status_filter = self.request.GET.get('tender_status', '')
        if tender_status_filter:
            queryset = queryset.filter(tender_status=tender_status_filter)
        
        stock_status = self.request.GET.get('stock_status', '')
        if stock_status:
            if stock_status == 'low':
                queryset = queryset.filter(quantity__lte=F('reorder_level'))
            elif stock_status == 'out':
                queryset = queryset.filter(quantity=0)
            elif stock_status == 'in_stock':
                queryset = queryset.filter(quantity__gt=0)
        
        min_price = self.request.GET.get('min_price', '')
        max_price = self.request.GET.get('max_price', '')
        if min_price and min_price != '':
            try:
                queryset = queryset.filter(cost_price__gte=float(min_price))
            except (ValueError, TypeError):
                pass
        if max_price and max_price != '':
            try:
                queryset = queryset.filter(cost_price__lte=float(max_price))
            except (ValueError, TypeError):
                pass
        
        # Sorting
        sort_by = self.request.GET.get('sort_by', '')
        if sort_by:
            if sort_by == 'name_asc':
                queryset = queryset.order_by('name')
            elif sort_by == 'name_desc':
                queryset = queryset.order_by('-name')
            elif sort_by == 'quantity_asc':
                queryset = queryset.order_by('quantity')
            elif sort_by == 'quantity_desc':
                queryset = queryset.order_by('-quantity')
            elif sort_by == 'price_asc':
                queryset = queryset.order_by('cost_price')
            elif sort_by == 'price_desc':
                queryset = queryset.order_by('-cost_price')
            elif sort_by == 'date_asc':
                queryset = queryset.order_by('date_created')
            elif sort_by == 'date_desc':
                queryset = queryset.order_by('-date_created')
            elif sort_by == 'sku_asc':
                queryset = queryset.order_by('sku')
            elif sort_by == 'sku_desc':
                queryset = queryset.order_by('-sku')
        else:
            queryset = queryset.order_by('-date_created')
        
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        queryset = self.get_queryset()
        
        # Calculate summary statistics
        total_items = queryset.count()
        total_value = queryset.aggregate(
            total_value=Sum(F('cost_price') * F('quantity'))
        )['total_value'] or 0
        
        status_counts = {
            'in_stock': queryset.filter(quantity__gt=F('reorder_level')).count(),
            'low_stock': queryset.filter(quantity__lte=F('reorder_level'), quantity__gt=0).count(),
            'out_of_stock': queryset.filter(quantity=0).count()
        }
        
        tender_counts = {
            'on_tender': queryset.filter(tender_status='on_tender').count(),
            'sold': queryset.filter(tender_status='sold').count(),
            'not_on_tender': queryset.filter(tender_status__in=['not_on_tender', '']).count()
        }
        
        # Filter options for template
        from .models import Category, Location, Office, Program, Supplier
        
        context.update({
            'total_items': total_items,
            'total_value': total_value,
            'status_counts': status_counts,
            'tender_counts': tender_counts,
            'categories': Category.objects.filter(user=self.request.user),
            'suppliers': Supplier.objects.filter(user=self.request.user),
            'locations': Location.objects.filter(user=self.request.user),
            'programs': Program.objects.filter(user=self.request.user),
            'offices': Office.objects.filter(user=self.request.user),
            'current_filters': self.request.GET,
            'generation_date': timezone.now(),
            'user': self.request.user,
            'is_pdf_export': self.request.GET.get('export') == 'pdf'
        })
        
        return context

    def render_to_response(self, context):
        if self.request.GET.get('export') == 'pdf':
            return self.generate_pdf(context)
        return super().render_to_response(context)

    def generate_pdf(self, context):
        """Generate PDF from the rendered HTML template"""
        # Render HTML template
        html_string = render_to_string('inventory/reports/catalog/inventory_catalog_pdf.html', context)
        
        # Create PDF
        font_config = FontConfiguration()
        
        # CSS for PDF styling
        pdf_css = CSS(string='''
            @page {
                size: A4;
                margin: 1cm;
                @top-center {
                    content: "Inventory Catalog Report";
                    font-size: 10pt;
                    color: #666;
                }
                @bottom-center {
                    content: "Page " counter(page) " of " counter(pages);
                    font-size: 8pt;
                    color: #666;
                }
            }
            
            body {
                font-family: Arial, sans-serif;
                font-size: 10pt;
                line-height: 1.4;
                color: #333;
            }
            
            .pdf-header {
                text-align: center;
                margin-bottom: 20px;
                border-bottom: 2px solid #1e40af;
                padding-bottom: 15px;
            }
            
            .pdf-title {
                font-size: 24pt;
                font-weight: bold;
                color: #1e40af;
                margin-bottom: 5px;
            }
            
            .pdf-subtitle {
                font-size: 12pt;
                color: #666;
                margin-bottom: 10px;
            }
            
            .summary-grid {
                display: grid;
                grid-template-columns: repeat(4, 1fr);
                gap: 10px;
                margin: 20px 0;
            }
            
            .summary-card {
                border: 1px solid #e5e7eb;
                border-left: 4px solid #1e40af;
                padding: 15px;
                background: white;
                border-radius: 4px;
            }
            
            .summary-card.total { border-left-color: #1e40af; }
            .summary-card.value { border-left-color: #10b981; }
            .summary-card.low-stock { border-left-color: #f59e0b; }
            .summary-card.out-of-stock { border-left-color: #ef4444; }
            
            .summary-label {
                font-size: 9pt;
                color: #666;
                margin-bottom: 5px;
            }
            
            .summary-value {
                font-size: 16pt;
                font-weight: bold;
                color: #1f2937;
            }
            
            table {
                width: 100%;
                border-collapse: collapse;
                margin: 20px 0;
                font-size: 9pt;
            }
            
            th {
                background-color: #1e40af;
                color: white;
                padding: 10px 8px;
                text-align: left;
                font-weight: bold;
                border: 1px solid #1e36a0;
            }
            
            td {
                padding: 8px;
                border: 1px solid #e5e7eb;
                vertical-align: top;
            }
            
            tr:nth-child(even) {
                background-color: #f8fafc;
            }
            
            .status-badge {
                padding: 3px 8px;
                border-radius: 12px;
                font-size: 8pt;
                font-weight: bold;
                text-align: center;
                display: inline-block;
            }
            
            .status-in-stock { background-color: #d1fae5; color: #065f46; }
            .status-low-stock { background-color: #fef3c7; color: #92400e; }
            .status-out-of-stock { background-color: #fee2e2; color: #991b1b; }
            
            .filters-section {
                background-color: #f0f9ff;
                border: 1px solid #bae6fd;
                border-radius: 6px;
                padding: 15px;
                margin: 15px 0;
            }
            
            .footer {
                text-align: center;
                margin-top: 30px;
                padding-top: 15px;
                border-top: 1px solid #e5e7eb;
                font-size: 8pt;
                color: #666;
            }
            
            .no-data {
                text-align: center;
                padding: 40px 20px;
                color: #666;
                font-style: italic;
            }
        ''', font_config=font_config)
        
        # Generate PDF
        html = HTML(string=html_string)
        pdf_file = html.write_pdf(stylesheets=[pdf_css])
        
        # Create response
        response = HttpResponse(pdf_file, content_type='application/pdf')
        filename = f"Inventory_Catalog_{timezone.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        
        return response


class Index(TemplateView):
    template_name = 'inventory/index.html'
    app_name ="CIC Fixed Assets Registry"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name

        # Add form options data for populating dropdowns
        if self.request.user.is_authenticated:
            context['categories'] = Category.objects.filter(user=self.request.user)
            context['suppliers'] = Supplier.objects.filter(user=self.request.user)
            context['locations'] = Location.objects.filter(user=self.request.user)
            context['programs'] = Program.objects.filter(user=self.request.user)
            context['offices'] = Office.objects.filter(user=self.request.user)
            context['units'] = Unit.objects.filter(user=self.request.user)
            context['tenders'] = Tender.objects.filter(user=self.request.user)
            context['tender_status_choices'] = InventoryItem.TENDER_STATUS_CHOICES
            context['tender_eligibility_choices'] = InventoryItem.TENDER_ELIGIBILITY_CHOICES
            context['depreciation_method_choices'] = InventoryItem.DEPRECIATION_METHOD_CHOICES
            context['inventory_valuation_method_choices'] = InventoryItem.VALUATION_METHOD_CHOICES
            context['current_condition_choices'] = InventoryItem.CURRENT_CONDITION_CHOICES
            context['asset_status_choices'] = InventoryItem.ASSET_STATUS_CHOICES
            context['disposal_reason_choices'] = InventoryItem.DISPOSAL_REASON_CHOICES

        return context

    def post(self, request):
        """Handle multi-form submissions from the index page"""
        form_type = request.POST.get('form_type')

        # Import forms here to avoid circular imports
        from .forms import (
            CategoryForm,
            InventoryItemForm,
            InventoryTransactionForm,
            LocationForm,
            OfficeForm,
            ProgramForm,
            SupplierForm,
            TenderForm,
            UnitForm,
        )

        # Initialize forms with user context
        form_kwargs = {'user': request.user}

        if form_type == 'category':
            form = CategoryForm(request.POST, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Category created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'supplier':
            form = SupplierForm(request.POST, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Supplier created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'location':
            form = LocationForm(request.POST, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Location created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'unit':
            form = UnitForm(request.POST, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Unit created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'office':
            form = OfficeForm(request.POST, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Office created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'program':
            form = ProgramForm(request.POST, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Program created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'inventory_item':
            form = InventoryItemForm(request.POST, request.FILES, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Inventory item created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'tender':
            form = TenderForm(request.POST, request.FILES, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Tender created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'transaction':
            form = InventoryTransactionForm(request.POST, **form_kwargs)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': True, 'message': 'Transaction created successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': form.errors})

        elif form_type == 'maintenance':
            # Handle maintenance form - need to create a maintenance form
            from .models import VehicleMaintenance
            try:
                item = InventoryItem.objects.get(pk=request.POST.get('item'), user=request.user)
                maintenance = VehicleMaintenance.objects.create(
                    item=item,
                    maintenance_type=request.POST.get('maintenance_type'),
                    service_date=request.POST.get('service_date'),
                    cost=request.POST.get('cost') or 0,
                    description=request.POST.get('description', ''),
                    user=request.user
                )
                return JsonResponse({'success': True, 'message': 'Maintenance record created successfully!'})
            except (InventoryItem.DoesNotExist, ValueError) as e:
                return JsonResponse({'success': False, 'errors': {'item': ['Invalid item selected']}})

        elif form_type == 'checklist':
            # Handle checklist form
            from .models import OfficerChecklist
            try:
                officer = get_user_model().objects.get(pk=request.POST.get('officer'))
                checklist = OfficerChecklist.objects.create(
                    officer=officer,
                    created_by=request.user,
                    reason=request.POST.get('reason'),
                    notes=request.POST.get('notes', '')
                )
                checklist.initiate_checklist()
                return JsonResponse({'success': True, 'message': 'Officer checklist created successfully!'})
            except get_user_model().DoesNotExist:
                return JsonResponse({'success': False, 'errors': {'officer': ['Invalid officer selected']}})

        else:
            return JsonResponse({'success': False, 'message': 'Invalid form type'})


@method_decorator(login_required(login_url='login'), name='dispatch')
class Dashboard(View):
    app_name = "Inventory Dashboard"
    
    def get_context_data(self, **kwargs):
        context = {}
        context['app_name'] = self.app_name
        return context
    
    def get(self, request):
        user = request.user
        items = InventoryItem.objects.filter(user=user.id, is_deleted=False).order_by('id')
        low_inventory = InventoryItem.objects.filter(
            user=user.id,
            quantity__lte=models.F('reorder_level'),
            quantity__gt=0,
            is_deleted=False
        )
        
        # Enhanced Tender Statistics
        tender_stats = self._get_tender_stats(user)
        
        # Enhanced Analytics Data
        analytics_data = self._get_analytics_data(user, items)
        
        # Enhanced Category Performance
        category_performance = self._get_category_performance(user)
        
        # Enhanced Location Analysis
        location_analysis = self._get_location_analysis(user)
        
        # Asset Health and Maintenance
        asset_health_data = self._get_asset_health_data(user)
        
        # Recent Activities
        recent_activities = self._get_recent_activities(user)
        
        # Critical Alerts
        critical_alerts = self._get_critical_alerts(user)
        
        # Top Categories
        top_categories = self._get_top_categories(user)
        
        # Chart Data for Dynamic Dashboard Visualization
        tender_timeline_data = self._get_tender_timeline_data(user)
        asset_condition_data = self._get_asset_condition_data(user)
        
        # Handle low inventory alerts
        if low_inventory.count() > 0:
            if low_inventory.count() > 1:
                messages.error(request, f'{low_inventory.count()} items have low inventory')
            else:
                messages.error(request, f'{low_inventory.count()} item has low inventory')
        
        low_inventory_ids = low_inventory.values_list('id', flat=True)
        
        # Get base context and add your data
        context = self.get_context_data()
        context.update({
            'items': items,
            'low_inventory_ids': low_inventory_ids,
            'tender_stats': tender_stats,
            **analytics_data,
            'category_performance': category_performance,
            'location_analysis': location_analysis,
            **asset_health_data,
            'recent_activities': recent_activities,
            'critical_alerts': critical_alerts,
            'top_categories': top_categories,
            'tender_timeline_data': tender_timeline_data,
            'asset_condition_data': asset_condition_data,
        })
        
        return render(request, 'inventory/dashboard.html', context)
    
    def _get_tender_stats(self, user):
        """Enhanced tender statistics with dynamic calculations"""
        total_tenders = Tender.objects.filter(user=user).count()
        active_tenders = Tender.objects.filter(
            user=user, 
            status__in=['PUBLISHED', 'OPEN']
        ).count()
        
        tenders_closing_soon = Tender.objects.filter(
            user=user,
            bid_closing_date__gte=date.today(),
            bid_closing_date__lte=date.today() + timezone.timedelta(days=7),
            status__in=['PUBLISHED', 'OPEN']
        ).count()
        
        # Financial calculations
        sold_items = InventoryItem.objects.filter(
            user=user,
            tender_status='TENDER_SOLD'
        )
        
        total_tender_revenue = sold_items.aggregate(
            total=Sum('tender_sale_price')
        )['total'] or 0
        
        total_tender_cost = sold_items.aggregate(
            total=Sum('cost_price')
        )['total'] or 0
        
        total_tender_profit = total_tender_revenue - total_tender_cost
        
        # Tender success rate
        completed_tenders = Tender.objects.filter(
            user=user,
            status='COMPLETED'
        ).count()
        
        successful_tenders = Tender.objects.filter(
            user=user,
            status='COMPLETED',
            tender_items__tender_status='TENDER_SOLD'
        ).distinct().count()
        
        tender_success_rate = (successful_tenders / completed_tenders * 100) if completed_tenders > 0 else 0
        
        return {
            'total_tenders': total_tenders,
            'active_tenders': active_tenders,
            'tenders_closing_soon': tenders_closing_soon,
            'items_on_tender': InventoryItem.objects.filter(
                user=user,
                tender_status='ON_TENDER'
            ).count(),
            'items_sold_via_tender': sold_items.count(),
            'tender_eligible_items': InventoryItem.objects.filter(
                user=user,
                tender_eligibility="ELIGIBLE",
                tender_status='NOT_ON_TENDER'
            ).count(),
            'total_tender_revenue': total_tender_revenue,
            'total_tender_profit': total_tender_profit,
            'tender_success_rate': round(tender_success_rate, 1),
        }

    def _get_data_integrity_metrics(self, user):
        """Calculate data integrity metrics based on data completeness"""
        items = InventoryItem.objects.filter(user=user, is_deleted=False)
        total_items = items.count()
        
        if total_items == 0:
            return 100  # No items means no data integrity issues
        
        # Calculate completeness scores for critical fields
        field_weights = {
            'name': 0.15,           # Always required
            'category': 0.15,       # Critical for organization
            'cost_price': 0.15,     # Critical for valuation
            'purchase_date': 0.10,  # Important for depreciation
            'location': 0.10,       # Important for tracking
            'current_condition': 0.10,  # Important for maintenance
            'asset_status': 0.10,   # Critical for asset management
            'quantity': 0.10,       # Critical for inventory
            'supplier': 0.05,       # Nice to have
        }
        
        completeness_scores = {}
        
        # Name completeness (should always be 100% since it's required)
        completeness_scores['name'] = 100
        
        # Category completeness
        category_complete = items.exclude(category__isnull=True).count()
        completeness_scores['category'] = (category_complete / total_items) * 100
        
        # Cost price completeness
        cost_price_complete = items.exclude(cost_price__isnull=True).count()
        completeness_scores['cost_price'] = (cost_price_complete / total_items) * 100
        
        # Purchase date completeness
        purchase_date_complete = items.exclude(purchase_date__isnull=True).count()
        completeness_scores['purchase_date'] = (purchase_date_complete / total_items) * 100
        
        # Location completeness
        location_complete = items.exclude(location__isnull=True).count()
        completeness_scores['location'] = (location_complete / total_items) * 100
        
        # Current condition completeness
        condition_complete = items.exclude(current_condition__isnull=True).count()
        completeness_scores['current_condition'] = (condition_complete / total_items) * 100
        
        # Asset status completeness (should always be 100% since it has default)
        completeness_scores['asset_status'] = 100
        
        # Quantity completeness (should always be 100% since it has default)
        completeness_scores['quantity'] = 100
        
        # Supplier completeness
        supplier_complete = items.exclude(supplier__isnull=True).count()
        completeness_scores['supplier'] = (supplier_complete / total_items) * 100
        
        # Calculate weighted average
        total_score = 0
        for field, weight in field_weights.items():
            total_score += completeness_scores[field] * weight
        
        return round(total_score, 1)
    
    def _get_analytics_data(self, user, items):
        """Calculate comprehensive analytics data"""
        # Total inventory value
        total_inventory_value = items.aggregate(
            total=Sum('cost_price')
        )['total'] or 0
        
        # Active assets (not disposed/destroyed)
        active_assets_count = items.filter(
            asset_status__in=['ACTIVE', 'FAULTY', 'TENDERED', 'MARKED_FOR_DISPOSAL']
        ).count()
        
        active_assets_percentage = (active_assets_count / items.count() * 100) if items.count() > 0 else 0
        
        # Maintenance efficiency (based on scheduled maintenance)
        total_maintenance = VehicleMaintenance.objects.filter(
            item__user=user,
            is_scheduled=True
        ).count()
        
        completed_maintenance = VehicleMaintenance.objects.filter(
            item__user=user,
            is_scheduled=True,
            service_date__lte=date.today()
        ).count()
        
        maintenance_efficiency = (completed_maintenance / total_maintenance * 100) if total_maintenance > 0 else 100
        
        # Upcoming maintenance count
        upcoming_maintenance_count = VehicleMaintenance.objects.filter(
            item__user=user,
            next_service_date__gte=date.today(),
            next_service_date__lte=date.today() + timezone.timedelta(days=30)
        ).count()
        
        # Inventory turnover (simplified calculation)
        total_sales = InventoryTransaction.objects.filter(
            item__user=user,
            transaction_type__in=['SALE', 'TENDER_SALE'],
            transaction_date__year=date.today().year
        ).aggregate(total_qty=Sum('quantity'))['total_qty'] or 0
        
        avg_inventory = items.aggregate(avg_qty=Avg('quantity'))['avg_qty'] or 1
        inventory_turnover = total_sales / avg_inventory if avg_inventory > 0 else 0
        
        # Average asset age
        assets_with_purchase_date = items.exclude(purchase_date__isnull=True)
        if assets_with_purchase_date.exists():
            total_age_days = sum(
                (date.today() - item.purchase_date).days 
                for item in assets_with_purchase_date
            )
            avg_asset_age = total_age_days / assets_with_purchase_date.count() / 365.25
        else:
            avg_asset_age = 0
        
        # Maintenance cost ratio
        total_maintenance_cost = VehicleMaintenance.objects.filter(
            item__user=user,
            service_date__year=date.today().year
        ).aggregate(total_cost=Sum('cost'))['total_cost'] or 0
        
        maintenance_cost_ratio = (total_maintenance_cost / total_inventory_value * 100) if total_inventory_value > 0 else 0
        
        # ROI on assets (simplified)
        total_revenue = InventoryTransaction.objects.filter(
            item__user=user,
            transaction_type__in=['SALE', 'TENDER_SALE'],
            transaction_date__year=date.today().year
        ).aggregate(total_revenue=Sum('unit_cost'))['total_revenue'] or 0
        
        asset_roi = (total_revenue / total_inventory_value * 100) if total_inventory_value > 0 else 0
        
        # Data integrity score
        data_integrity_score = self._get_data_integrity_metrics(user)
        
        return {
            'total_inventory_value': total_inventory_value,
            'active_assets_count': active_assets_count,
            'active_assets_percentage': round(active_assets_percentage, 1),
            'maintenance_efficiency': round(maintenance_efficiency, 1),
            'upcoming_maintenance_count': upcoming_maintenance_count,
            'inventory_turnover': round(inventory_turnover, 1),
            'avg_asset_age': round(avg_asset_age, 1),
            'maintenance_cost_ratio': round(maintenance_cost_ratio, 1),
            'asset_roi': round(asset_roi, 1),
            'data_integrity_score': data_integrity_score,
        }
    
    def _get_category_performance(self, user):
        """Get performance metrics by category"""
        categories = Category.objects.filter(user=user)
        performance_data = []
        
        for category in categories:
            category_items = InventoryItem.objects.filter(
                user=user,
                category=category,
                is_deleted=False
            )
            
            item_count = category_items.count()
            total_value = category_items.aggregate(
                total=Sum('cost_price')
            )['total'] or 0
            
            if item_count > 0:
                performance_data.append({
                    'name': category.name,
                    'count': item_count,
                    'value': total_value,
                    'avg_value': total_value / item_count,
                })
        
        return sorted(performance_data, key=lambda x: x['value'], reverse=True)[:10]
    
    def _get_location_analysis(self, user):
        """Analyze inventory by location"""
        locations = Location.objects.filter(user=user)
        location_data = []
        
        for location in locations:
            location_items = InventoryItem.objects.filter(
                user=user,
                location=location,
                is_deleted=False
            )
            
            item_count = location_items.count()
            total_capacity = 100  # This could be a field in Location model
            utilization = (item_count / total_capacity * 100) if total_capacity > 0 else 0
            
            if item_count > 0:
                location_data.append({
                    'name': location.name,
                    'item_count': item_count,
                    'utilization': round(utilization, 1),
                })
        
        return sorted(location_data, key=lambda x: x['item_count'], reverse=True)[:8]
    
    def _get_asset_health_data(self, user):
        """Calculate asset health metrics"""
        items = InventoryItem.objects.filter(user=user, is_deleted=False)
        
        # Count by condition
        condition_counts = {
            'NEW': items.filter(current_condition='NEW').count(),
            'GOOD': items.filter(current_condition='GOOD').count(),
            'FAIR': items.filter(current_condition='FAIR').count(),
            'POOR': items.filter(current_condition='POOR').count(),
            'DAMAGED': items.filter(current_condition='DAMAGED').count(),
        }
        
        # Calculate health score (weighted average)
        total_items = items.count()
        if total_items > 0:
            health_score = (
                condition_counts['NEW'] * 100 +
                condition_counts['GOOD'] * 80 +
                condition_counts['FAIR'] * 60 +
                condition_counts['POOR'] * 30 +
                condition_counts['DAMAGED'] * 10
            ) / total_items
        else:
            health_score = 0
        
        # Assets needing attention - FIXED: Use actual fields instead of properties
        needs_attention = items.filter(
            models.Q(current_condition__in=['POOR', 'DAMAGED']) |
            models.Q(asset_status='FAULTY')
        ).count()

        # Add maintenance needs by checking VehicleMaintenance records
        overdue_maintenance_count = VehicleMaintenance.objects.filter(
            item__user=user,
            next_service_date__lt=date.today(),
            is_scheduled=True
        ).count()

        # Combine both counts
        needs_attention += overdue_maintenance_count
        
        healthy_assets = total_items - needs_attention
        
        return {
            'asset_health_score': round(health_score, 1),
            'healthy_assets': healthy_assets,
            'needs_attention': needs_attention,
            'condition_counts': condition_counts,
        }
    
    def _get_recent_activities(self, user):
        """Get recent system activities"""
        recent_history = InventoryHistory.objects.filter(
            user=user
        ).select_related('item').order_by('-timestamp')[:10]
        
        activities = []
        icon_mapping = {
            'STOCK_IN': 'fa-box',
            'STOCK_OUT': 'fa-shipping-fast',
            'NEW': 'fa-plus',
            'EDIT': 'fa-edit',
            'TENDER_SOLD': 'fa-gavel',
            'MAINTENANCE': 'fa-wrench',
            'DISPOSAL': 'fa-trash',
        }
        
        for history in recent_history:
            activities.append({
                'icon': icon_mapping.get(history.action, 'fa-info-circle'),
                'description': f"{history.get_action_display()} - {history.item.name}",
                'timestamp': history.timestamp.strftime('%Y-%m-%d %H:%M'),
            })
        
        return activities
    
    def _get_critical_alerts(self, user):
        """Generate critical alerts"""
        alerts = []
        
        # Low stock alerts
        low_stock_items = InventoryItem.objects.filter(
            user=user,
            quantity__lte=models.F('reorder_level'),
            quantity__gt=0,
            is_deleted=False
        )
        
        if low_stock_items.exists():
            alerts.append({
                'title': 'Low Stock Alert',
                'description': f'{low_stock_items.count()} items are below reorder level',
                'time': 'Just now',
                'priority': 'high',
            })
        
        # Registration expiry alerts
        expiring_registrations = InventoryItem.objects.filter(
            user=user,
            registration_expiry_date__lte=date.today() + timezone.timedelta(days=30),
            registration_expiry_date__gte=date.today(),
            is_deleted=False
        )
        
        if expiring_registrations.exists():
            alerts.append({
                'title': 'Vehicle Registration Expiry',
                'description': f'{expiring_registrations.count()} vehicle registrations expiring soon',
                'time': 'Today',
                'priority': 'medium',
            })
        
        # Maintenance due alerts - FIXED: Use actual VehicleMaintenance model
        overdue_maintenance = VehicleMaintenance.objects.filter(
            item__user=user,
            next_service_date__lt=date.today(),
            is_scheduled=True
        )
        
        if overdue_maintenance.exists():
            alerts.append({
                'title': 'Overdue Maintenance',
                'description': f'{overdue_maintenance.count()} maintenance tasks overdue',
                'time': 'Attention needed',
                'priority': 'high',
            })
        
        return alerts[:5]  # Return top 5 alerts
    
    def _get_top_categories(self, user):
        """Get top performing categories"""
        categories = Category.objects.filter(user=user)
        top_categories = []
        
        for category in categories:
            category_items = InventoryItem.objects.filter(
                user=user,
                category=category,
                is_deleted=False
            )
            
            if category_items.exists():
                total_value = category_items.aggregate(
                    total=Sum('cost_price')
                )['total'] or 0
                
                total_items_value = InventoryItem.objects.filter(
                    user=user,
                    is_deleted=False
                ).aggregate(total=Sum('cost_price'))['total'] or 1
                
                performance_percentage = (total_value / total_items_value * 100)
                
                top_categories.append({
                    'name': category.name,
                    'performance': round(performance_percentage, 1),
                    'items': category_items.count(),
                    'value': total_value,
                })
        
        return sorted(top_categories, key=lambda x: x['performance'], reverse=True)[:5]
    
    def _get_tender_timeline_data(self, user):
        """Get tender performance data for timeline chart"""
        # Get tenders from the last 12 months, grouped by month
        twelve_months_ago = date.today() - timezone.timedelta(days=365)
        
        tenders = Tender.objects.filter(
            user=user,
            publication_date__gte=twelve_months_ago
        ).order_by('publication_date')
        
        # Group by month
        monthly_data = {}
        for tender in tenders:
            month_key = tender.publication_date.strftime('%Y-%m')
            if month_key not in monthly_data:
                monthly_data[month_key] = {
                    'tender_count': 0,
                    'total_revenue': 0,
                    'successful_tenders': 0
                }
            
            monthly_data[month_key]['tender_count'] += 1
            
            # Calculate revenue from this tender
            tender_revenue = tender.tender_items.filter(
                tender_status='TENDER_SOLD'
            ).aggregate(total=Sum('tender_sale_price'))['total'] or 0
            monthly_data[month_key]['total_revenue'] += tender_revenue
            
            # Count successful tenders (those with at least one sold item)
            if tender.tender_items.filter(tender_status='TENDER_SOLD').exists():
                monthly_data[month_key]['successful_tenders'] += 1
        
        # Fill in missing months and prepare data for chart
        months = []
        tender_counts = []
        revenues = []
        success_rates = []
        
        current_date = twelve_months_ago
        while current_date <= date.today():
            month_key = current_date.strftime('%Y-%m')
            month_name = current_date.strftime('%b %Y')
            
            if month_key in monthly_data:
                data = monthly_data[month_key]
                months.append(month_name)
                tender_counts.append(data['tender_count'])
                revenues.append(float(data['total_revenue']))
                success_rate = (data['successful_tenders'] / data['tender_count'] * 100) if data['tender_count'] > 0 else 0
                success_rates.append(round(success_rate, 1))
            else:
                months.append(month_name)
                tender_counts.append(0)
                revenues.append(0)
                success_rates.append(0)
            
            # Move to next month
            if current_date.month == 12:
                current_date = current_date.replace(year=current_date.year + 1, month=1)
            else:
                current_date = current_date.replace(month=current_date.month + 1)
        
        return {
            'months': months[-12:],  # Last 12 months
            'tender_counts': tender_counts[-12:],
            'revenues': revenues[-12:],
            'success_rates': success_rates[-12:],
        }

    def _get_asset_condition_data(self, user):
        """Get asset condition distribution data"""
        items = InventoryItem.objects.filter(user=user, is_deleted=False)
        
        condition_counts = items.values('current_condition').annotate(
            count=Count('id'),
            total_value=Sum('cost_price')
        ).order_by('current_condition')
        
        # Map to ensure all conditions are represented
        condition_data = {
            'NEW': {'count': 0, 'value': 0},
            'GOOD': {'count': 0, 'value': 0},
            'FAIR': {'count': 0, 'value': 0},
            'POOR': {'count': 0, 'value': 0},
            'DAMAGED': {'count': 0, 'value': 0},
            'BROKEN': {'count': 0, 'value': 0},
        }
        
        for condition in condition_counts:
            condition_name = condition['current_condition']
            if condition_name in condition_data:
                condition_data[condition_name] = {
                    'count': condition['count'],
                    'value': condition['total_value'] or 0
                }
        
        # Also get assets without condition set
        no_condition_count = items.filter(current_condition__isnull=True).count()
        no_condition_value = items.filter(current_condition__isnull=True).aggregate(
            total=Sum('cost_price')
        )['total'] or 0
        
        if no_condition_count > 0:
            condition_data['UNKNOWN'] = {
                'count': no_condition_count,
                'value': no_condition_value
            }
        
        return condition_data


class SignUpView(View):
	def get(self, request):
		form = UserRegisterForm()
		return render(request, 'inventory/signup.html', {'form': form})

	def post(self, request):
		form = UserRegisterForm(request.POST)

		if form.is_valid():
			form.save()
			user = authenticate(
				username=form.cleaned_data['username'],
				password=form.cleaned_data['password1']
			)

			login(request, user)
			return redirect('index')

		return render(request, 'inventory/signup.html', {'form': form})


# Category Views
class InventoryCategoryListView(LoginRequiredMixin, ListView):
    model = Category
    template_name = 'inventory/category/category_list.html'
    context_object_name = 'categories'
    paginate_by = 12
    app_name = "Inventory"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_queryset(self):
        queryset = Category.objects.filter(user=self.request.user)
        query = self.request.GET.get('q')
        if query:
            queryset = queryset.filter(name__icontains=query)
        return queryset.order_by('name')

class InventoryCategoryCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Category
    form_class = CategoryForm
    template_name = 'inventory/category/category_form.html'
    success_url = reverse_lazy('inventory:inventory_category_list')
    success_message = "Category created successfully!"
    app_name = "Inventory"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        response = super().form_valid(form)
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            messages.success(self.request, self.success_message)
            html = render_to_string('inventory/partials/messages.html', {'messages': messages.get_messages(self.request)})
            return JsonResponse({'success': True, 'html': html})
        return response

    def form_invalid(self, form):
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            html = render_to_string('inventory/partials/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'html': html})
        return super().form_invalid(form)

class InventoryCategoryDetailView(LoginRequiredMixin, DetailView):
    model = Category
    template_name = 'inventory/category/category_detail.html'
    context_object_name = 'category'
    app_name = "Inventory"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_object(self):
        return get_object_or_404(Category, pk=self.kwargs.get('pk'), user=self.request.user)

class InventoryCategoryDeleteView(LoginRequiredMixin, DeleteView):
    model = Category
    template_name = 'inventory/category/category_confirm_delete.html'
    success_url = reverse_lazy('inventory:inventory_category_list')
    context_object_name = 'category'

    def get_object(self):
        return get_object_or_404(Category, pk=self.kwargs.get('pk'), user=self.request.user)

    def form_valid(self, form):
        messages.success(self.request, f"Category '{self.object.name}' deleted successfully.")
        return super().form_valid(form)

class InventoryCategoryUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    template_name = 'inventory/category/category_form.html'
    success_url = reverse_lazy('inventory:inventory_category_list')
    success_message = "Category updated successfully!"
    app_name = "Inventory"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_object(self):
        obj = get_object_or_404(Category, pk=self.kwargs.get('pk'), user=self.request.user)
        return obj

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            messages.success(self.request, self.success_message)
            html = render_to_string('inventory/partials/messages.html', {'messages': messages.get_messages(self.request)})
            return JsonResponse({'success': True, 'html': html})
        return response

    def form_invalid(self, form):
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            html = render_to_string('inventory/partials/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'html': html})
        return super().form_invalid(form)

# Program Views
class InventoryProgramListView(ListView):
    model = Program
    template_name = 'inventory/program/program_list.html'
    context_object_name = 'cic_programs'
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_queryset(self):
        return Program.objects.filter(user=self.request.user)


class InventoryProgramCreateView(CreateView):
    model = Program
    form_class = ProgramForm
    template_name = 'inventory/program/program_form.html'
    success_url = reverse_lazy('inventory:inventory_program_list')
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class InventoryProgramDetailView(DetailView):
    model = Program
    template_name = 'inventory/program/program_detail.html'
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

class InventoryProgramUpdateView(UpdateView):
    model = Program
    form_class = ProgramForm
    template_name = 'inventory/program/program_form.html'
    success_url = reverse_lazy('inventory:inventory_program_list')
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

class InventoryProgramDeleteView(DeleteView):
    model = Program
    template_name = 'inventory/program/program_confirm_delete.html'
    success_url = reverse_lazy('inventory:inventory_program_list')
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

# Supplier Views
class SupplierListView(ListView):
    model = Supplier
    template_name = 'inventory/supplier/supplier_list.html'
    context_object_name = 'suppliers'
    paginate_by = 12  # Add this line to specify 12 items per page

    def get_context_data(self, **kwargs):
        # First get the existing context from our superclass
        context = super().get_context_data(**kwargs)
        # Then add your extra context
        context.update({
            'app_name': 'Inventory', 
            'model_name': 'Supplier'
        })
        return context

    def get_queryset(self):
        return Supplier.objects.filter(user=self.request.user)

class SupplierCreateView(CreateView):
    model = Supplier
    form_class = SupplierForm  # Define this in forms.py
    template_name = 'inventory/supplier/supplier_form.html'
    success_url = reverse_lazy('inventory:supplier_list')
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

class SupplierDetailView(DetailView):
    model = Supplier
    template_name = 'inventory/supplier/supplier_detail.html'
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

class SupplierUpdateView(UpdateView):
    model = Supplier
    form_class = SupplierForm
    template_name = 'inventory/supplier/supplier_form.html'
    success_url = reverse_lazy('inventory:supplier_list')
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

class SupplierDeleteView(DeleteView):
    model = Supplier
    template_name = 'inventory/supplier/supplier_confirm_delete.html'
    success_url = reverse_lazy('inventory:supplier_list')
    app_name = "Inventory"  # Added app_name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

# Unit Views
class UnitListView(ListView):
    model = Unit
    template_name = 'inventory/unit/unit_list.html'
    context_object_name = 'units'

    def get_queryset(self):
        return Unit.objects.filter(user=self.request.user)

class UnitCreateView(CreateView):
    model = Unit
    form_class = UnitForm  # Define this in forms.py
    template_name = 'inventory/unit/unit_form.html'
    success_url = reverse_lazy('inventory:unit_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

class UnitDetailView(DetailView):
    model = Unit
    template_name = 'inventory/unit/unit_detail.html'

class UnitUpdateView(UpdateView):
    model = Unit
    form_class = UnitForm
    template_name = 'inventory/unit/unit_form.html'
    success_url = reverse_lazy('inventory:unit_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

class UnitDeleteView(DeleteView):
    model = Unit
    template_name = 'inventory/unit/unit_confirm_delete.html'
    success_url = reverse_lazy('inventory:unit_list')

# Location Views
class LocationListView(ListView):
    model = Location
    template_name = 'inventory/location/location_list.html'
    context_object_name = 'locations'
    paginate_by = 12

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': 'Inventory',
            'model_name': 'Location'
        })
        return context

    def get_queryset(self):
        return Location.objects.filter(user=self.request.user)

class LocationCreateView(CreateView):
    model = Location
    form_class = LocationForm  # Define this in forms.py
    template_name = 'inventory/location/location_form.html'
    success_url = reverse_lazy('inventory:location_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

class LocationDetailView(DetailView):
    model = Location
    template_name = 'inventory/location/location_detail.html'

class LocationUpdateView(UpdateView):
    model = Location
    form_class = LocationForm
    template_name = 'inventory/location/location_form.html'
    success_url = reverse_lazy('inventory:location_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

class LocationDeleteView(DeleteView):
    model = Location
    template_name = 'inventory/location/location_confirm_delete.html'
    success_url = reverse_lazy('inventory:location_list')

class OfficeListView(LoginRequiredMixin, ListView):
    model = Office
    template_name = 'inventory/office/office_list.html'
    context_object_name = 'offices'
    paginate_by = 10
    
    def get_queryset(self):
        return Office.objects.filter(user=self.request.user).order_by('name')

class OfficeCreateView(LoginRequiredMixin, CreateView):
    model = Office
    form_class = OfficeForm
    template_name = 'inventory/office/office_form.html'
    success_url = reverse_lazy('inventory:office_list')
    
    def get_form_kwargs(self):
        """Inject the user into the form's kwargs"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

class OfficeUpdateView(LoginRequiredMixin, UpdateView):
    model = Office
    form_class = OfficeForm
    template_name = 'inventory/office/office_form.html'
    success_url = reverse_lazy('inventory:office_list')
    
    def get_object(self, queryset=None):
        """Get the office object and ensure it belongs to the current user"""
        obj = get_object_or_404(Office, pk=self.kwargs.get('pk'))
        if obj.user != self.request.user:
            raise Http404("Office not found.")
        return obj
    
    def get_form_kwargs(self):
        """Inject the user into the form's kwargs"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

class OfficeDeleteView(LoginRequiredMixin, DeleteView):
    model = Office
    template_name = 'inventory/office/office_confirm_delete.html'
    success_url = reverse_lazy('inventory:office_list')
    
    def get_object(self, queryset=None):
        """Get the office object and ensure it belongs to the current user"""
        obj = get_object_or_404(Office, pk=self.kwargs.get('pk'))
        if obj.user != self.request.user:
            raise Http404("Office not found.")
        return obj

class OfficeDetailView(LoginRequiredMixin, DetailView):
    model = Office
    template_name = 'inventory/office/office_detail.html'
    context_object_name = 'office'
    
    def get_object(self, queryset=None):
        """Get the office object and ensure it belongs to the current user"""
        obj = get_object_or_404(Office, pk=self.kwargs.get('pk'))
        if obj.user != self.request.user:
            raise Http404("Office not found.")
        return obj

class AddItem(LoginRequiredMixin, CreateView):
    model = InventoryItem
    form_class = InventoryItemForm
    template_name = 'inventory/item_form.html'
    success_url = reverse_lazy('inventory:dashboard')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        # user is already set in form.save()
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = Category.objects.filter(user=self.request.user)
        context['app_name'] = 'Inventory'
        return context

class EditItem(LoginRequiredMixin, UpdateView):
	model = InventoryItem
	form_class = InventoryItemForm
	template_name = 'inventory/item_form.html'
	success_url = reverse_lazy('inventory:dashboard')

	def get_form_kwargs(self):
		kwargs = super().get_form_kwargs()
		kwargs['user'] = self.request.user
		return kwargs

class DeleteItem(LoginRequiredMixin, DeleteView):
	model = InventoryItem
	template_name = 'inventory/delete_item.html'
	success_url = reverse_lazy('inventory:dashboard')
	context_object_name = 'item'

class AssestListView(LoginRequiredMixin, ListView):
    model = InventoryItem
    template_name = 'inventory/item/assets_list.html'
    context_object_name = 'assets'
    paginate_by = 12
    ordering = ['-date_created']

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q', '')
        filter_id = self.request.GET.get('id', '')
        category = self.request.GET.get('category', '')

        if filter_id:
            return queryset.filter(id=filter_id)
        if search_query:
            return queryset.filter(
                Q(name__icontains=search_query) |
                Q(sku__icontains=search_query) |
                Q(vehicle_registration__icontains=search_query) |
                Q(program__icontains=search_query) |
                Q(category__icontains=search_query) |
                Q(user__icontains=search_query)
            )
        if category:
            return queryset.filter(category__icontains=category)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['filter_id'] = self.request.GET.get('id', '')
        context['category'] = self.request.GET.get('category', '')
        return context

    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'inventory/item/partials/item_list_rows.html'
        return super().render_to_response(context, **response_kwargs)

class InventoryItemListView(LoginRequiredMixin, ListView):
    model = InventoryItem
    template_name = 'inventory/item/item_list_new.html'
    context_object_name = 'items'
    paginate_by = 12
    ordering = ['-date_created']

    def get_queryset(self):
        queryset = InventoryItem.objects.filter(user=self.request.user, is_deleted=False)\
            .select_related('category', 'supplier', 'location', 'unit', 'program', 'office', 'tender')
        
        # Search functionality - FIXED: Handle empty search query properly
        search_query = self.request.GET.get('q', '').strip()
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query) |
                Q(sku__icontains=search_query) |
                Q(description__icontains=search_query) |
                Q(vehicle_registration__icontains=search_query) |
                Q(officer__icontains=search_query) |
                Q(category__name__icontains=search_query) |
                Q(supplier__name__icontains=search_query) |
                Q(location__name__icontains=search_query) |
                Q(program__name__icontains=search_query) |
                Q(office__name__icontains=search_query)
            )
        
        # Rest of your filter code remains the same...
        # Filter by category
        category_filter = self.request.GET.get('category', '')
        if category_filter:
            queryset = queryset.filter(category__id=category_filter)
        
        # Filter by supplier
        supplier_filter = self.request.GET.get('supplier', '')
        if supplier_filter:
            queryset = queryset.filter(supplier__id=supplier_filter)
        
        # Filter by location
        location_filter = self.request.GET.get('location', '')
        if location_filter:
            queryset = queryset.filter(location__id=location_filter)
        
        # Filter by program
        program_filter = self.request.GET.get('program', '')
        if program_filter:
            queryset = queryset.filter(program__id=program_filter)
        
        # Filter by office
        office_filter = self.request.GET.get('office', '')
        if office_filter:
            queryset = queryset.filter(office__id=office_filter)

        # NEW: Filter by tender status
        tender_status_filter = self.request.GET.get('tender_status', '')
        if tender_status_filter:
            queryset = queryset.filter(tender_status=tender_status_filter)

        # NEW: Filter by tender
        tender_filter = self.request.GET.get('tender', '')
        if tender_filter:
            queryset = queryset.filter(tender__id=tender_filter)

        # NEW: Filter by tender eligible items only
        is_tender_eligible = self.request.GET.get('is_tender_eligible')
        if is_tender_eligible:
            queryset = queryset.filter(is_tender_eligible=True)
        
        # Filter by stock status
        stock_status = self.request.GET.get('stock_status', '')
        if stock_status:
            if stock_status == 'low':
                queryset = queryset.filter(quantity__lte=F('reorder_level'))
            elif stock_status == 'out':
                queryset = queryset.filter(quantity=0)
            elif stock_status == 'in_stock':
                queryset = queryset.filter(quantity__gt=0)
        
        # Filter by price range - FIXED: Handle empty values
        min_price = self.request.GET.get('min_price', '')
        max_price = self.request.GET.get('max_price', '')
        if min_price and min_price != '':
            try:
                queryset = queryset.filter(cost_price__gte=float(min_price))
            except (ValueError, TypeError):
                pass
        if max_price and max_price != '':
            try:
                queryset = queryset.filter(cost_price__lte=float(max_price))
            except (ValueError, TypeError):
                pass
        
        # Sort functionality
        sort_by = self.request.GET.get('sort_by', '')
        if sort_by:
            if sort_by == 'name_asc':
                queryset = queryset.order_by('name')
            elif sort_by == 'name_desc':
                queryset = queryset.order_by('-name')
            elif sort_by == 'quantity_asc':
                queryset = queryset.order_by('quantity')
            elif sort_by == 'quantity_desc':
                queryset = queryset.order_by('-quantity')
            elif sort_by == 'price_asc':
                queryset = queryset.order_by('cost_price')
            elif sort_by == 'price_desc':
                queryset = queryset.order_by('-cost_price')
            elif sort_by == 'date_asc':
                queryset = queryset.order_by('date_created')
            elif sort_by == 'date_desc':
                queryset = queryset.order_by('-date_created')
            elif sort_by == 'sku_asc':
                queryset = queryset.order_by('sku')
            elif sort_by == 'sku_desc':
                queryset = queryset.order_by('-sku')
            elif sort_by == 'tender_status_asc':
                queryset = queryset.order_by('tender_status')
            elif sort_by == 'tender_status_desc':
                queryset = queryset.order_by('-tender_status')
        else:
            # Default ordering
            queryset = queryset.order_by('-date_created')
        
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Add all filter parameters to context
        context['search_query'] = self.request.GET.get('q', '')
        context['category_filter'] = self.request.GET.get('category', '')
        context['supplier_filter'] = self.request.GET.get('supplier', '')
        context['location_filter'] = self.request.GET.get('location', '')
        context['program_filter'] = self.request.GET.get('program', '')
        context['office_filter'] = self.request.GET.get('office', '')
        context['tender_status_filter'] = self.request.GET.get('tender_status', '')  # NEW
        context['tender_filter'] = self.request.GET.get('tender', '')  # NEW
        context['is_tender_eligible'] = self.request.GET.get('is_tender_eligible', '')  # NEW
        context['stock_status'] = self.request.GET.get('stock_status', '')
        context['min_price'] = self.request.GET.get('min_price', '')
        context['max_price'] = self.request.GET.get('max_price', '')
        context['sort_by'] = self.request.GET.get('sort_by', '')
        
        # Add filter options for dropdowns
        context['categories'] = Category.objects.filter(user=self.request.user)
        context['suppliers'] = Supplier.objects.filter(user=self.request.user)
        context['locations'] = Location.objects.filter(user=self.request.user)
        context['programs'] = Program.objects.filter(user=self.request.user)
        context['offices'] = Office.objects.filter(user=self.request.user)
        context['tenders'] = Tender.objects.filter(user=self.request.user)  # NEW
        context['tender_status_choices'] = InventoryItem.TENDER_STATUS_CHOICES  # NEW
        
        # Build query string for pagination (preserve all filters)
        query_params = []
        for key, value in self.request.GET.items():
            if key != 'page' and value:  # Skip page parameter and empty values
                query_params.append(f"{key}={value}")
        
        context['query_string'] = '&'.join(query_params)
        if context['query_string']:
            context['query_string'] = '&' + context['query_string']
        
        return context
    
class InventoryItemCreateView(CreateView):
    model = InventoryItem
    form_class = InventoryItemForm
    template_name = 'inventory/item/item_form.html'
    success_url = reverse_lazy('inventory:item_list')

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, f'Item "{form.instance.name}" created successfully!')
        return super().form_valid(form)
    
    def get_form_kwargs(self):
        """Inject the user into the form's kwargs"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

# In your views.py
class InventoryItemDetailView(DetailView):
    model = InventoryItem
    template_name = 'inventory/item/item_detail.html'
    
    def get_object(self, queryset=None):
        # Try to get by SKU first
        sku = self.kwargs.get('sku')
        if sku:
            try:
                item = InventoryItem.objects.get(sku=sku, user=self.request.user)
                print(f"Found item by SKU: {sku}, PK: {item.pk}, SKU: {item.sku}")
                return item
            except InventoryItem.DoesNotExist:
                print(f"Item with SKU {sku} not found")
                pass
        
        # Fall back to PK if SKU is not provided or not found
        pk = self.kwargs.get('pk')
        if pk:
            item = get_object_or_404(InventoryItem, pk=pk, user=self.request.user)
            print(f"Found item by PK: {pk}, SKU: {item.sku}")
            return item
        
        # If neither SKU nor PK is provided, raise 404
        raise Http404("No inventory item found.")
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Add tender-related context
        item = self.object
        context['tender_history'] = InventoryHistory.objects.filter(
            item=item,
            action__in=['TENDER_PROPOSED', 'TENDER_LISTED', 'TENDER_SOLD', 'TENDER_CANCELLED', 'TENDER_RETURNED']
        ).order_by('-timestamp')
        
        # Add tender eligibility context
        context['can_be_put_on_tender'] = (
            item.is_tender_eligible_status and 
            item.tender_status == 'NOT_ON_TENDER'
        )
        
        # Add debug information
        context['debug_item'] = {
            'pk': self.object.pk if self.object else None,
            'sku': self.object.sku if self.object else None,
            'name': self.object.name if self.object else None,
        }
        context['app_name'] = 'Inventory'
        return context

class InventoryItemUpdateView(UpdateView):
    model = InventoryItem
    form_class = InventoryItemForm
    template_name = 'inventory/item/item_form.html'
    
    def get_object(self, queryset=None):
        # Try to get by SKU first
        sku = self.kwargs.get('sku')
        if sku:
            try:
                return InventoryItem.objects.get(sku=sku, user=self.request.user)
            except InventoryItem.DoesNotExist:
                pass
        
        # Fall back to PK if SKU is not provided or not found
        pk = self.kwargs.get('pk')
        if pk:
            return get_object_or_404(InventoryItem, pk=pk, user=self.request.user)
        
        # If neither SKU nor PK is provided, raise 404
        raise Http404("No inventory item found.")
    
    def get_success_url(self):
        # Try to redirect to SKU-based URL if available
        if self.object.sku:
            return reverse_lazy('inventory:item_detail', kwargs={'sku': self.object.sku})
        else:
            return reverse_lazy('inventory:item_detail_by_pk', kwargs={'pk': self.object.pk})
    
    def get_form_kwargs(self):
        """Inject the user into the form's kwargs"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, f'Item "{form.instance.name}" updated successfully!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class InventoryItemDeleteView(DeleteView):
    model = InventoryItem
    template_name = 'inventory/item/item_confirm_delete.html'
    
    def get_object(self, queryset=None):
        # Try to get by SKU first
        sku = self.kwargs.get('sku')
        if sku:
            try:
                return InventoryItem.objects.get(sku=sku, user=self.request.user)
            except InventoryItem.DoesNotExist:
                pass
        
        # Fall back to PK if SKU is not provided or not found
        pk = self.kwargs.get('pk')
        if pk:
            return get_object_or_404(InventoryItem, pk=pk, user=self.request.user)
        
        # If neither SKU nor PK is provided, raise 404
        raise Http404("No inventory item found.")
    
    def get_success_url(self):
        messages.success(self.request, 'Item deleted successfully!')
        return reverse_lazy('inventory:item_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context


# ============================================================================
# DOCUMENTATION VIEWS
# ============================================================================

class DocumentationView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/documentation.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

def documentation_pdf_view(request):
    """Generate PDF documentation"""
    import io

    from django.http import HttpResponse
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    # Create the PDF object
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()

    # Create custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        alignment=TA_CENTER,
        textColor=colors.darkblue
    )

    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=18,
        spaceAfter=20,
        textColor=colors.darkgreen
    )

    subheading_style = ParagraphStyle(
        'CustomSubheading',
        parent=styles['Heading3'],
        fontSize=14,
        spaceAfter=15,
        textColor=colors.darkred
    )

    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=11,
        spaceAfter=12
    )

    # Build PDF content
    content = []

    # Title page
    content.append(Paragraph("Inventory Management System", title_style))
    content.append(Paragraph("Complete Documentation & User Manual", heading_style))
    content.append(Paragraph(f"Version 2.0 | Generated on {timezone.now().strftime('%B %d, %Y')}", normal_style))
    content.append(PageBreak())

    # Table of contents
    content.append(Paragraph("Table of Contents", title_style))

    toc_data = [
        ["Section", "Page"],
        ["Overview", "1"],
        ["Installation", "2"],
        ["Configuration", "3"],
        ["Inventory Management", "4"],
        ["Tender System", "5"],
        ["Maintenance Tracking", "6"],
        ["Reporting & Analytics", "7"],
        ["Notifications", "8"],
        ["API Endpoints", "9"],
        ["Troubleshooting", "10"],
        ["FAQ", "11"]
    ]

    toc_table = Table(toc_data, colWidths=[4*inch, 2*inch])
    toc_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 14),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))

    content.append(toc_table)
    content.append(PageBreak())

    # Overview section
    content.append(Paragraph("1. Overview", title_style))
    content.append(Paragraph("The Inventory Management System is a comprehensive solution designed for organizations to efficiently manage their inventory, track assets, handle tender processes, and maintain detailed records of all activities.", normal_style))

    # Key features
    content.append(Paragraph("Key Features:", subheading_style))
    features = [
        "Real-time inventory tracking",
        "Automated tender management",
        "Vehicle maintenance scheduling",
        "Comprehensive reporting",
        "Officer accountability checklists",
        "Activity history tracking"
    ]

    for feature in features:
        content.append(Paragraph(f"• {feature}", normal_style))

    content.append(Spacer(1, 12))

    # Installation section
    content.append(PageBreak())
    content.append(Paragraph("2. Installation", title_style))
    content.append(Paragraph("System Requirements:", subheading_style))

    requirements = [
        "Python 3.8 or higher",
        "Django 4.0 or higher",
        "PostgreSQL or SQLite database",
        "2GB RAM minimum"
    ]

    for req in requirements:
        content.append(Paragraph(f"• {req}", normal_style))

    content.append(Paragraph("Installation Steps:", subheading_style))
    steps = [
        "1. Clone the repository",
        "2. Install dependencies with pip install -r requirements.txt",
        "3. Configure environment variables",
        "4. Run migrations with python manage.py migrate",
        "5. Start the server with python manage.py runserver"
    ]

    for step in steps:
        content.append(Paragraph(step, normal_style))

    # Add more sections...
    content.append(PageBreak())
    content.append(Paragraph("3. Inventory Management", title_style))
    content.append(Paragraph("Core inventory tracking and management features allow you to:", normal_style))

    inventory_features = [
        "Add, edit, and delete inventory items",
        "Track quantities and locations",
        "Monitor stock levels and reorder points",
        "Organize items by categories",
        "Manage suppliers and vendors"
    ]

    for feature in inventory_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Tender system section
    content.append(PageBreak())
    content.append(Paragraph("4. Tender System", title_style))
    content.append(Paragraph("The tender system enables efficient asset disposal through:", normal_style))

    tender_features = [
        "Create tenders with multiple items",
        "Set reserve prices and bidding timelines",
        "Collect and manage bids from vendors",
        "Evaluate and select winning bids",
        "Track tender performance and outcomes"
    ]

    for feature in tender_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Maintenance tracking section
    content.append(PageBreak())
    content.append(Paragraph("5. Maintenance Tracking", title_style))
    content.append(Paragraph("Vehicle and equipment maintenance management includes:", normal_style))

    maintenance_features = [
        "Schedule recurring maintenance",
        "Track service costs and providers",
        "Monitor maintenance history",
        "Set up automated reminders",
        "Generate maintenance reports"
    ]

    for feature in maintenance_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Reporting section
    content.append(PageBreak())
    content.append(Paragraph("6. Reporting & Analytics", title_style))
    content.append(Paragraph("Comprehensive reporting tools provide:", normal_style))

    reporting_features = [
        "Inventory summary reports",
        "Low stock alerts and recommendations",
        "Valuation and depreciation analysis",
        "Tender performance tracking",
        "Maintenance cost analysis",
        "Export options (CSV, PDF)"
    ]

    for feature in reporting_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Generate PDF
    doc.build(content)

    # Return PDF response
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="inventory_system_documentation_{timezone.now().strftime("%Y%m%d")}.pdf"'

    return response


# ============================================================================
# AUTOMATION DOCUMENTATION VIEWS
# ============================================================================

class AutomationDocumentationView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/automation_documentation.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory Automation'
        context['current_year'] = timezone.now().year
        return context

def automation_documentation_pdf_view(request):
    """Generate PDF documentation for automation features"""
    import io

    from django.http import HttpResponse
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    # Create the PDF object
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()

    # Create custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        alignment=TA_CENTER,
        textColor=colors.darkblue
    )

    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=18,
        spaceAfter=20,
        textColor=colors.darkgreen
    )

    subheading_style = ParagraphStyle(
        'CustomSubheading',
        parent=styles['Heading3'],
        fontSize=14,
        spaceAfter=15,
        textColor=colors.darkred
    )

    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=11,
        spaceAfter=12
    )

    # Build PDF content
    content = []

    # Title page
    content.append(Paragraph("Inventory Management System", title_style))
    content.append(Paragraph("Automation Features Documentation", heading_style))
    content.append(Paragraph(f"Version 2.0 | Generated on {timezone.now().strftime('%B %d, %Y')}", normal_style))
    content.append(PageBreak())

    # Table of contents
    content.append(Paragraph("Table of Contents", title_style))

    toc_data = [
        ["Section", "Page"],
        ["Overview", "1"],
        ["SKU & Barcode Automation", "2"],
        ["Cost Calculation Automation", "3"],
        ["Depreciation Automation", "4"],
        ["Tender Management Automation", "5"],
        ["Maintenance Automation", "6"],
        ["Disposal Workflow Automation", "7"],
        ["Officer Checklist Automation", "8"],
        ["Field Validation Automation", "9"],
        ["History & Audit Trail Automation", "10"],
        ["Notification System Automation", "11"],
        ["Development Patterns", "12"],
        ["Integration Points", "13"]
    ]

    toc_table = Table(toc_data, colWidths=[4*inch, 2*inch])
    toc_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 14),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))

    content.append(toc_table)
    content.append(PageBreak())

    # Overview section
    content.append(Paragraph("1. Overview", title_style))
    content.append(Paragraph("This documentation covers the automated workflows and system triggers built into the Inventory Management System. These automation features reduce manual data entry, ensure consistency, and maintain comprehensive audit trails.", normal_style))

    content.append(Paragraph("Key Automation Areas:", subheading_style))
    automation_areas = [
        "SKU and barcode generation",
        "Cost price calculations",
        "Asset depreciation tracking",
        "Tender management workflows",
        "Maintenance scheduling",
        "Disposal processes",
        "Officer accountability checklists",
        "Field validation and cleaning",
        "Audit history tracking",
        "Notification system"
    ]

    for area in automation_areas:
        content.append(Paragraph(f"• {area}", normal_style))

    content.append(Spacer(1, 12))

    # SKU Automation section
    content.append(PageBreak())
    content.append(Paragraph("2. SKU & Barcode Automation", title_style))
    content.append(Paragraph("Automatic SKU generation and barcode creation triggered when new inventory items are created.", normal_style))

    content.append(Paragraph("Automated Processes:", subheading_style))
    sku_processes = [
        "SKU generation with pattern: CAT-OFF-YEAR-ID",
        "Barcode string assignment (matches SKU)",
        "QR code image generation linking to item detail page",
        "Barcode image generation for physical tracking"
    ]

    for process in sku_processes:
        content.append(Paragraph(f"• {process}", normal_style))

    content.append(Paragraph("Dependencies:", subheading_style))
    dependencies = [
        "Category code from Category model",
        "Office acronym from Office model", 
        "Purchase date for year component",
        "Auto-increment from database ID"
    ]

    for dep in dependencies:
        content.append(Paragraph(f"• {dep}", normal_style))

    # Continue with other sections...
    content.append(PageBreak())
    content.append(Paragraph("3. Cost Calculation Automation", title_style))
    content.append(Paragraph("Automatic cost price calculation based on inventory valuation methods and purchase transactions.", normal_style))

    content.append(Paragraph("Valuation Methods:", subheading_style))
    methods = [
        "FIFO (First-In, First-Out)",
        "LIFO (Last-In, First-Out)", 
        "Weighted Average"
    ]

    for method in methods:
        content.append(Paragraph(f"• {method}", normal_style))

    # Add more automation sections as needed...

    # Generate PDF
    doc.build(content)

    # Return PDF response
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="automation_documentation_{timezone.now().strftime("%Y%m%d")}.pdf"'

    return response

# ============================================================================
# AJAX AND API VIEWS FOR DYNAMIC FUNCTIONALITY
# ============================================================================

# Tender Views
class TenderListView(LoginRequiredMixin, ListView):
    model = Tender
    template_name = 'inventory/tender/tender_list.html'
    context_object_name = 'tenders'
    paginate_by = 20
    
    def get_queryset(self):
        queryset = Tender.objects.filter(user=self.request.user).select_related('user')
        
        # Get search parameters directly from GET (safer than form validation for filters)
        tender_number = self.request.GET.get('tender_number', '').strip()
        title = self.request.GET.get('title', '').strip()
        status = self.request.GET.get('status', '').strip()
        bid_type = self.request.GET.get('bid_type', '').strip()
        start_date = self.request.GET.get('start_date', '').strip()
        end_date = self.request.GET.get('end_date', '').strip()
        is_active_only = self.request.GET.get('is_active_only')
        
        # Apply filters if values are provided
        if tender_number:
            queryset = queryset.filter(tender_number__icontains=tender_number)
        if title:
            queryset = queryset.filter(title__icontains=title)
        if status:
            queryset = queryset.filter(status=status)
        if bid_type:
            queryset = queryset.filter(bid_type=bid_type)
        if is_active_only:
            queryset = queryset.filter(is_active=True)
        
        # Handle date filtering properly
        if start_date:
            try:
                # Convert string to date object for proper filtering
                from datetime import datetime
                start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
                queryset = queryset.filter(publication_date__gte=start_date_obj)
            except (ValueError, TypeError):
                # If date format is invalid, skip this filter
                pass
        
        if end_date:
            try:
                from datetime import datetime
                end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
                queryset = queryset.filter(publication_date__lte=end_date_obj)
            except (ValueError, TypeError):
                pass
        
        return queryset.order_by('-publication_date')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Initialize search form with GET data
        context['search_form'] = TenderSearchForm(self.request.GET)
        
        # Optimize the active tenders count by using the same base queryset
        base_queryset = Tender.objects.filter(user=self.request.user)
        context['active_tenders'] = base_queryset.filter(
            status__in=['PUBLISHED', 'OPEN']
        ).count()
        
        # Add total counts for context
        context['total_tenders'] = base_queryset.count()
        context['app_name'] = 'Inventory'
        
        return context

class TenderDetailView(LoginRequiredMixin, DetailView):
    model = Tender
    template_name = 'inventory/tender/tender_detail.html'
    context_object_name = 'tender'
    
    def get_queryset(self):
        return Tender.objects.filter(user=self.request.user).prefetch_related(
            'tender_items', 'bids'
        )
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tender = self.object
        context['items'] = tender.tender_items.all()
        context['bids'] = tender.bids.all().order_by('bid_amount')
        context['bid_stats'] = tender.bids.aggregate(
            total_bids=Count('id'),
            min_bid=Min('bid_amount'),
            max_bid=Max('bid_amount'),
            avg_bid=Avg('bid_amount')
        )
        context['award_form'] = TenderAwardForm(tender=tender)
        context['app_name'] = 'Inventory'  # Consistent with your pattern
        return context

class TenderCreateView(LoginRequiredMixin, CreateView):
    model = Tender
    form_class = TenderForm
    template_name = 'inventory/tender/tender_form.html'
    success_url = reverse_lazy('inventory:tender_list')
    app_name = "Inventory"
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs
    
    def form_valid(self, form):
        form.instance.user = self.request.user
        result = super().form_valid(form)
        messages.success(self.request, f'Tender {self.object.tender_number} created successfully!')
        return result
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

class TenderUpdateView(LoginRequiredMixin, UpdateView):
    model = Tender
    form_class = TenderForm
    template_name = 'inventory/tender/tender_form.html'
    success_url = reverse_lazy('inventory:tender_list')
    app_name = "Inventory"
    
    def get_queryset(self):
        return Tender.objects.filter(user=self.request.user)
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs
    
    def form_valid(self, form):
        result = super().form_valid(form)
        messages.success(self.request, f'Tender {self.object.tender_number} updated successfully!')
        return result
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

class TenderDeleteView(LoginRequiredMixin, DeleteView):
    model = Tender
    template_name = 'inventory/tender/tender_confirm_delete.html'
    success_url = reverse_lazy('inventory:tender_list')
    app_name = "Inventory"
    
    def get_queryset(self):
        return Tender.objects.filter(user=self.request.user)
    
    def get_success_url(self):
        messages.success(self.request, 'Tender deleted successfully!')
        return super().get_success_url()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

class TenderAssignItemsView(LoginRequiredMixin, View):
    template_name = 'inventory/tender/tender_assign_items.html'
    
    def get(self, request, pk):
        tender = get_object_or_404(Tender, pk=pk, user=request.user)
        form = TenderItemAssignmentForm(user=request.user, tender=tender)
        context = {
            'tender': tender,
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)
    
    def post(self, request, pk):
        tender = get_object_or_404(Tender, pk=pk, user=request.user)
        form = TenderItemAssignmentForm(request.POST, user=request.user, tender=tender)
        
        if form.is_valid():
            items = form.cleaned_data['items']
            reserve_price = form.cleaned_data.get('reserve_price')
            conditions = form.cleaned_data.get('conditions', '')
            
            for item in items:
                item.put_on_tender(tender, reserve_price, conditions)
                
                # Create history entry
                InventoryHistory.objects.create(
                    item=item,
                    action='TENDER_LISTED',
                    quantity_before=item.pre_tender_quantity,
                    quantity_after=item.quantity,
                    note=f"Item put on tender {tender.tender_number}",
                    user=request.user,
                    tender=tender
                )
            
            messages.success(request, f'{len(items)} items assigned to tender successfully!')
            return redirect('inventory:tender_detail', pk=tender.pk)
        
        context = {
            'tender': tender,
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)

class TenderAwardView(LoginRequiredMixin, View):
    template_name = 'inventory/tender/tender_award.html'
    
    def get(self, request, pk):
        tender = get_object_or_404(Tender, pk=pk, user=request.user)
        form = TenderAwardForm(tender=tender)
        context = {
            'tender': tender,
            'form': form,
            'items': tender.tender_items.all(),
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)
    
    def post(self, request, pk):
        tender = get_object_or_404(Tender, pk=pk, user=request.user)
        form = TenderAwardForm(request.POST, tender=tender)
        
        if form.is_valid():
            bid = form.cleaned_data['bid']
            final_sale_price = form.cleaned_data['final_sale_price']
            award_date = form.cleaned_data.get('award_date') or date.today()
            notes = form.cleaned_data.get('notes', '')
            
            # Award the bid
            bid.status = 'AWARDED'
            bid.evaluation_notes = notes
            bid.save()
            
            # Reject other bids
            TenderBid.objects.filter(tender=tender).exclude(pk=bid.pk).update(status='REJECTED')
            
            # Award items to the winning bidder
            items = tender.tender_items.all()
            for item in items:
                item.award_tender(
                    sale_price=final_sale_price / len(items) if len(items) > 1 else final_sale_price,
                    buyer_info=bid.bidder_name,
                    award_date=award_date
                )
            
            # Update tender status
            tender.status = 'AWARDED'
            tender.award_date = award_date
            tender.save()
            
            messages.success(request, f'Tender awarded to {bid.bidder_name} successfully!')
            return redirect('inventory:tender_detail', pk=tender.pk)
        
        context = {
            'tender': tender,
            'form': form,
            'items': tender.tender_items.all(),
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)

# Tender Bid Views
class TenderBidCreateView(LoginRequiredMixin, CreateView):
    model = TenderBid
    form_class = TenderBidForm
    template_name = 'inventory/tender/tenderbid_form.html'
    app_name = "Inventory"
    
    def dispatch(self, request, *args, **kwargs):
        self.tender = get_object_or_404(Tender, pk=kwargs['tender_pk'], user=request.user)
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tender'] = self.tender
        context['app_name'] = self.app_name
        return context
    
    def form_valid(self, form):
        form.instance.tender = self.tender
        result = super().form_valid(form)
        messages.success(self.request, 'Bid submitted successfully!')
        return result
    
    def get_success_url(self):
        return reverse_lazy('inventory:tender_detail', kwargs={'pk': self.tender.pk})

class TenderBidUpdateView(LoginRequiredMixin, UpdateView):
    model = TenderBid
    form_class = TenderBidForm
    template_name = 'inventory/tender/tenderbid_form.html'
    app_name = "Inventory"
    
    def get_queryset(self):
        return TenderBid.objects.filter(tender__user=self.request.user)
    
    def get_success_url(self):
        return reverse_lazy('inventory:tender_detail', kwargs={'pk': self.object.tender.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def form_valid(self, form):
        result = super().form_valid(form)
        messages.success(self.request, 'Bid updated successfully!')
        return result

class TenderBidDeleteView(LoginRequiredMixin, DeleteView):
    model = TenderBid
    template_name = 'inventory/tender/tenderbid_confirm_delete.html'
    app_name = "Inventory"
    
    def get_queryset(self):
        return TenderBid.objects.filter(tender__user=self.request.user)
    
    def get_success_url(self):
        messages.success(self.request, 'Bid deleted successfully!')
        return reverse_lazy('inventory:tender_detail', kwargs={'pk': self.object.tender.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

# Dashboard and Reports
class TenderDashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/tender/tender_dashboard.html'
    app_name = "Inventory"
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user_tenders = Tender.objects.filter(user=self.request.user)
        
        # Statistics
        context['total_tenders'] = user_tenders.count()
        context['active_tenders'] = user_tenders.filter(status__in=['PUBLISHED', 'OPEN']).count()
        context['awarded_tenders'] = user_tenders.filter(status='AWARDED').count()
        context['completed_tenders'] = user_tenders.filter(status='COMPLETED').count()
        
        # Recent tenders
        context['recent_tenders'] = user_tenders.order_by('-created_date')[:5]
        
        # Tenders closing soon (within 7 days)
        context['closing_soon'] = user_tenders.filter(
            bid_closing_date__gte=date.today(),
            bid_closing_date__lte=date.today() + timezone.timedelta(days=7),
            status__in=['PUBLISHED', 'OPEN']
        )
        
        # Financial summary
        tender_items = InventoryItem.objects.filter(
            tender__user=self.request.user, 
            tender_status='TENDER_SOLD'
        )
        context['total_sales'] = tender_items.aggregate(Sum('tender_sale_price'))['tender_sale_price__sum'] or 0
        context['total_profit'] = tender_items.aggregate(
            total_profit=Sum('tender_sale_price') - Sum('cost_price')
        )['total_profit'] or 0
        
        context['app_name'] = self.app_name
        return context

# NEW: Additional Tender Management Views
class BulkTenderAssignmentView(LoginRequiredMixin, View):
    template_name = 'inventory/tender/bulk_tender_assignment.html'
    
    def get(self, request):
        form = BulkTenderAssignmentForm(user=request.user)
        context = {
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)
    
    def post(self, request):
        form = BulkTenderAssignmentForm(request.POST, user=request.user)
        
        if form.is_valid():
            items = form.cleaned_data['items']
            tender = form.cleaned_data['tender']
            default_reserve_price = form.cleaned_data.get('default_reserve_price')
            default_conditions = form.cleaned_data.get('default_conditions', '')
            
            success_count = 0
            for item in items:
                try:
                    item.put_on_tender(tender, default_reserve_price, default_conditions)
                    
                    # Create history entry
                    InventoryHistory.objects.create(
                        item=item,
                        action='TENDER_LISTED',
                        quantity_before=item.pre_tender_quantity,
                        quantity_after=item.quantity,
                        note=f"Bulk assigned to tender {tender.tender_number}",
                        user=request.user,
                        tender=tender
                    )
                    success_count += 1
                except Exception as e:
                    messages.warning(request, f'Could not assign {item.name}: {str(e)}')
            
            if success_count > 0:
                messages.success(request, f'{success_count} items assigned to tender successfully!')
            
            return redirect('inventory:tender_detail', pk=tender.pk)
        
        context = {
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)

class ItemTenderEligibilityView(LoginRequiredMixin, View):
    template_name = 'inventory/tender/item_tender_eligibility.html'
    
    def get(self, request):
        form = ItemTenderEligibilityForm(user=request.user)
        context = {
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)
    
    def post(self, request):
        form = ItemTenderEligibilityForm(request.POST, user=request.user)
        
        if form.is_valid():
            items = form.cleaned_data['items']
            is_tender_eligible = form.cleaned_data['is_tender_eligible']
            tender_conditions = form.cleaned_data.get('tender_conditions', '')
            
            updated_count = 0
            for item in items:
                item.is_tender_eligible = is_tender_eligible
                if tender_conditions:
                    item.tender_conditions = tender_conditions
                item.save()
                updated_count += 1
            
            status = "eligible" if is_tender_eligible else "not eligible"
            messages.success(request, f'{updated_count} items marked as {status} for tender!')
            
            return redirect('inventory:item_list')
        
        context = {
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)

# AJAX Views for dynamic functionality
@login_required
def update_tender_status(request, pk):
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        tender = get_object_or_404(Tender, pk=pk, user=request.user)
        new_status = request.POST.get('status')
        
        if new_status in dict(Tender.TENDER_STATUS_CHOICES):
            old_status = tender.status
            tender.status = new_status
            if new_status == 'COMPLETED':
                tender.completion_date = date.today()
                tender.close_tender()  # Use the model method
            elif new_status == 'CANCELLED':
                tender.cancel_tender()  # Use the model method
            tender.save()
            
            return JsonResponse({
                'success': True, 
                'new_status': tender.get_status_display(),
                'old_status': old_status
            })
    
    return JsonResponse({'success': False})

@login_required
def update_item_tender_status(request, item_id):
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        item = get_object_or_404(InventoryItem, pk=item_id, user=request.user)
        form = ItemTenderStatusForm(request.POST, user=request.user)
        
        if form.is_valid():
            item.tender_status = form.cleaned_data['tender_status']
            item.tender = form.cleaned_data.get('tender')
            item.tender_reserve_price = form.cleaned_data.get('tender_reserve_price')
            item.tender_sale_price = form.cleaned_data.get('tender_sale_price')
            item.tender_buyer = form.cleaned_data.get('tender_buyer', '')
            item.tender_notes = form.cleaned_data.get('tender_notes', '')
            item.save()
            
            # Create history entry
            InventoryHistory.objects.create(
                item=item,
                action='TENDER_PROPOSED' if item.tender_status == 'TENDER_PROPOSED' else 'EDIT',
                quantity_before=item.quantity,
                quantity_after=item.quantity,
                note=f"Tender status updated to {item.get_tender_status_display()}",
                user=request.user,
                tender=item.tender
            )
            
            return JsonResponse({
                'success': True, 
                'new_status': item.get_tender_status_display()
            })
        else:
            return JsonResponse({
                'success': False, 
                'errors': form.errors
            })
    
    return JsonResponse({'success': False})

@login_required
def get_tender_items(request, tender_id):
    tender = get_object_or_404(Tender, pk=tender_id, user=request.user)
    items = list(tender.tender_items.values(
        'id', 'name', 'sku', 'tender_reserve_price', 'tender_status'
    ))
    return JsonResponse(items, safe=False)

@login_required
def tender_financial_summary(request, tender_id):
    tender = get_object_or_404(Tender, pk=tender_id, user=request.user)
    
    items = tender.tender_items.all()
    total_reserve = sum(item.tender_reserve_price or 0 for item in items)
    sold_items = items.filter(tender_status='TENDER_SOLD')
    total_sold = sum(item.tender_sale_price or 0 for item in sold_items)
    total_cost = sum(item.cost_price for item in sold_items)
    profit = total_sold - total_cost
    
    return JsonResponse({
        'total_items': items.count(),
        'sold_items': sold_items.count(),
        'total_reserve_value': float(total_reserve),
        'total_sale_value': float(total_sold),
        'total_cost': float(total_cost),
        'profit': float(profit),
        'profit_percentage': (profit / total_cost * 100) if total_cost > 0 else 0
    })

@login_required
def quick_tender_create(request):
    if request.method == 'POST':
        form = QuickTenderCreateForm(request.POST, user=request.user)
        if form.is_valid():
            tender = form.save()
            return JsonResponse({
                'success': True,
                'tender_id': tender.id,
                'tender_number': tender.tender_number,
                'message': f'Tender {tender.tender_number} created successfully!'
            })
        else:
            return JsonResponse({
                'success': False,
                'errors': form.errors
            })
    else:
        form = QuickTenderCreateForm(user=request.user)
        return render(request, 'inventory/tender/quick_tender_form.html', {
            'form': form,
            'app_name': 'Inventory'
        })

# ============================================================================
# END OF TENDER VIEWS
# ============================================================================


def user_notifications(request):
    notifications = Notification.objects.filter(user=request.user, is_read=False)
    return render(request, 'inventory/notifications.html', {'notifications': notifications})


####### OFFICER CHECKLIST VIEWS #######

@login_required
def officer_checklist_view(request, officer_id):
    """View to display and manage officer checklist"""
    officer = get_object_or_404(get_user_model(), id=officer_id)
    
    # Check if user has permission (e.g., HR or admin)
    if not (request.user.is_staff or request.user == officer):
        raise PermissionDenied("You do not have permission to view this checklist")
    
    # Get or create checklist
    checklist = OfficerChecklist.objects.filter(officer=officer, status__in=['PENDING', 'REJECTED']).first()
    if not checklist and request.user.is_staff:
        checklist = OfficerChecklist.objects.create(
            officer=officer,
            created_by=request.user,
            reason="Offboarding",
            status='PENDING'
        )
        checklist.initiate_checklist()
    
    if not checklist:
        messages.error(request, "No active checklist found for this officer.")
        return redirect('home')  # Adjust redirect as needed
    
    # Get checklist items
    checklist_items = InventoryItem.generate_officer_asset_checklist(officer)
    
    if request.method == 'POST':
        if 'submit_checklist' in request.POST and request.user == officer:
            notes = request.POST.get('notes', '')
            checklist.submit_checklist(notes=notes)
            messages.success(request, "Checklist submitted successfully.")
            return redirect('officer_checklist', officer_id=officer.id)
        
        elif 'approve_checklist' in request.POST and request.user.is_staff:
            notes = request.POST.get('notes', '')
            checklist.approve_checklist(reviewer=request.user, notes=notes)
            messages.success(request, "Checklist approved successfully.")
            return redirect('officer_checklist', officer_id=officer.id)
        
        elif 'reject_checklist' in request.POST and request.user.is_staff:
            notes = request.POST.get('notes', '')
            checklist.reject_checklist(reviewer=request.user, notes=notes)
            messages.success(request, "Checklist rejected. Officer has been notified.")
            return redirect('officer_checklist', officer_id=officer.id)
        
        elif 'mark_for_disposal' in request.POST and request.user.is_staff:
            item_ids = request.POST.getlist('item_ids')
            reason = request.POST.get('disposal_reason')
            notes = request.POST.get('disposal_notes', '')
            if item_ids and reason:
                checklist.mark_assets_for_disposal(item_ids, reason, notes, user=request.user)
                messages.success(request, "Selected assets marked for disposal.")
            else:
                messages.error(request, "Please select assets and provide a disposal reason.")
            return redirect('officer_checklist', officer_id=officer.id)
    
    context = {
        'checklist': checklist,
        'officer': officer,
        'checklist_items': checklist_items,
        'can_submit': request.user == officer and checklist.status in ['PENDING', 'REJECTED'],
        'can_review': request.user.is_staff and checklist.status == 'SUBMITTED',
        'can_mark_for_disposal': request.user.is_staff and checklist.status in ['PENDING', 'SUBMITTED', 'REJECTED'],
        'disposal_reasons': InventoryItem.DISPOSAL_REASON_CHOICES,
    }
    return render(request, 'inventory/officer_checklist.html', context)


@login_required
def checklist_audit_trail_view(request, checklist_id):
    """View to display the audit trail for a specific checklist"""
    checklist = get_object_or_404(OfficerChecklist, id=checklist_id)
    
    # Check if user has permission (e.g., HR, admin, or the officer)
    if not (request.user.is_staff or request.user == checklist.officer):
        raise PermissionDenied("You do not have permission to view this audit trail")
    
    # Generate audit trail report
    audit_trail = OfficerChecklist.generate_audit_trail_report(checklist_id)
    
    context = {
        'checklist': checklist,
        'officer': checklist.officer,
        'audit_trail': audit_trail,
    }
    return render(request, 'inventory/audit_trail.html', context)


@login_required
def dispose_asset_view(request, checklist_id):
    """View to dispose assets marked for disposal in a checklist"""
    checklist = get_object_or_404(OfficerChecklist, id=checklist_id)
    
    # Check if user has permission (e.g., HR or admin)
    if not request.user.is_staff:
        raise PermissionDenied("You do not have permission to dispose assets")
    
    # Get assets marked for disposal
    disposal_items = checklist.items.filter(asset_status='MARKED_FOR_DISPOSAL')
    
    if request.method == 'POST':
        item_ids = request.POST.getlist('item_ids')
        notes = request.POST.get('disposal_notes', '')
        disposal_date = request.POST.get('disposal_date') or timezone.now().date()
        
        if item_ids:
            checklist.dispose_checklist_assets(item_ids, disposal_date=disposal_date, notes=notes, user=request.user)
            messages.success(request, "Selected assets have been disposed.")
            return redirect('officer_checklist', officer_id=checklist.officer.id)
        else:
            messages.error(request, "Please select assets to dispose.")
    
    context = {
        'checklist': checklist,
        'officer': checklist.officer,
        'disposal_items': disposal_items,
    }
    return render(request, 'inventory/dispose_asset.html', context)


@login_required
def depreciation_report_view(request):
    """View to display the depreciation report with interactive chart filters"""
    start_date = request.GET.get('start_date', datetime.date.today().isoformat())
    end_date = request.GET.get('end_date', datetime.date.today().isoformat())
    
    try:
        start_date = datetime.date.fromisoformat(start_date)
        end_date = datetime.date.fromisoformat(end_date)
    except ValueError:
        messages.error(request, "Invalid date format. Using current date.")
        start_date = end_date = datetime.date.today()
    
    report_data = InventoryItem.generate_depreciation_report(
        user=request.user,
        start_date=start_date,
        end_date=end_date
    )
    
    # Prepare chart data for each asset
    chart_data = []
    max_years = 0
    for item in report_data['report']:
        if item['error'] or item['is_fully_depreciated']:
            continue  # Skip assets with errors or fully depreciated
        
        years = list(range(item['purchase_date'].year, item['purchase_date'].year + item['useful_life_years'] + 1))
        max_years = max(max_years, len(years))
        values = []
        for year in years:
            dep_info = InventoryItem.objects.get(sku=item['sku']).calculate_depreciated_value(
                as_of_date=datetime.date(year, 12, 31)
            )
            values.append(float(dep_info['depreciated_value']))
        
        chart_data.append({
            'label': f"{item['name']} ({item['sku']})",
            'data': values,
            'borderColor': f'rgba({hash(item["sku"]) % 255}, {hash(item["sku"]) // 255 % 255}, {hash(item["sku"]) // 65536 % 255}, 1)',
            'fill': False,
            'asset_status': item['asset_status'],
            'category': item['category'],
            'depreciation_method': item['depreciation_method'],
            'remaining_life_years': float(item['remaining_life_years'])
        })
    
    # Prepare filter options
    categories = Category.objects.filter(user=request.user).values_list('name', flat=True)
    statuses = [choice[1] for choice in InventoryItem.ASSET_STATUS_CHOICES if choice[0] in ['ACTIVE', 'FAULTY', 'TENDERED', 'MARKED_FOR_DISPOSAL']]
    depreciation_methods = [choice[1] for choice in InventoryItem.DEPRECIATION_METHOD_CHOICES]
    
    context = {
        'report': report_data['report'],
        'total_cost_price': report_data['total_cost_price'],
        'total_depreciated_value': report_data['total_depreciated_value'],
        'start_date': start_date,
        'end_date': end_date,
        'chart_data': chart_data,
        'chart_labels': [str(year) for year in range(min(years) if chart_data else datetime.date.today().year, max(years) + 1)] if chart_data else [],
        'categories': list(categories),
        'statuses': statuses,
        'depreciation_methods': depreciation_methods,
        'max_useful_life': max(item['useful_life_years'] for item in report_data['report'] if not item['error']) if report_data['report'] else 10
    }
    return render(request, 'inventory/depreciation_report.html', context)


from contract.forms import (
    CoffeeExportForm,
    CoffeeVarietyForm,
    ContractForm,
    ContractIDForm,
    CountryForm,
    CustomUserCreationForm,
    ExporterForm,
    QualityControlForm,
    ShipmentForm,
    WorldMajorRegionForm,
    WorldSubRegionForm,
)


@login_required(login_url='login')
def multi_form_index(request):
    # Initialize inventory forms
    category_form = CategoryForm(user=request.user)
    supplier_form = SupplierForm(user=request.user)
    location_form = LocationForm(user=request.user)
    unit_form = UnitForm(user=request.user)
    office_form = OfficeForm(user=request.user)
    program_form = ProgramForm(user=request.user)
    inventory_item_form = InventoryItemForm(user=request.user)
    tender_form = TenderForm(user=request.user)

    if request.method == 'POST':
        form_type = request.POST.get('form_type')

        # Determine which form to process based on form_type
        if form_type == 'category':
            category_form = CategoryForm(request.POST, user=request.user)
            if category_form.is_valid():
                category_form.save()
                return JsonResponse({'success': True, 'message': 'Category saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': category_form.errors})

        elif form_type == 'supplier':
            supplier_form = SupplierForm(request.POST, user=request.user)
            if supplier_form.is_valid():
                supplier_form.save()
                return JsonResponse({'success': True, 'message': 'Supplier saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': supplier_form.errors})

        elif form_type == 'location':
            location_form = LocationForm(request.POST, user=request.user)
            if location_form.is_valid():
                location_form.save()
                return JsonResponse({'success': True, 'message': 'Location saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': location_form.errors})

        elif form_type == 'unit':
            unit_form = UnitForm(request.POST, user=request.user)
            if unit_form.is_valid():
                unit_form.save()
                return JsonResponse({'success': True, 'message': 'Unit saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': unit_form.errors})

        elif form_type == 'office':
            office_form = OfficeForm(request.POST, user=request.user)
            if office_form.is_valid():
                office_form.save()
                return JsonResponse({'success': True, 'message': 'Office saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': office_form.errors})

        elif form_type == 'program':
            program_form = ProgramForm(request.POST, user=request.user)
            if program_form.is_valid():
                program_form.save()
                return JsonResponse({'success': True, 'message': 'Program saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': program_form.errors})

        elif form_type == 'inventory_item':
            inventory_item_form = InventoryItemForm(request.POST, request.FILES, user=request.user)
            if inventory_item_form.is_valid():
                inventory_item_form.save()
                return JsonResponse({'success': True, 'message': 'Inventory item saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': inventory_item_form.errors})

        elif form_type == 'tender':
            tender_form = TenderForm(request.POST, request.FILES, user=request.user)
            if tender_form.is_valid():
                tender_form.save()
                return JsonResponse({'success': True, 'message': 'Tender saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': tender_form.errors})

        else:
            return JsonResponse({'success': False, 'message': 'Invalid form type'})

    # Render the index page with all forms
    context = {
        'category_form': category_form,
        'supplier_form': supplier_form,
        'location_form': location_form,
        'unit_form': unit_form,
        'office_form': office_form,
        'program_form': program_form,
        'inventory_item_form': inventory_item_form,
        'tender_form': tender_form,
    }
    return render(request, "inventory/multi_form_index.html", context)


class TransactionListView(LoginRequiredMixin, ListView):
    """List all transactions with filtering and search"""
    model = InventoryTransaction
    template_name = 'inventory/transactions/list.html'
    context_object_name = 'transactions'
    paginate_by = 20
    
    def get_queryset(self):
        queryset = InventoryTransaction.objects.filter(
            item__user=self.request.user
        ).select_related('item', 'item__category', 'item__unit', 'user')
        
        # Apply filters from search form
        search_form = TransactionSearchForm(self.request.GET, user=self.request.user)
        if search_form.is_valid():
            data = search_form.cleaned_data
            
            if data.get('item'):
                queryset = queryset.filter(item=data['item'])
            
            if data.get('transaction_type'):
                queryset = queryset.filter(transaction_type=data['transaction_type'])
            
            if data.get('start_date'):
                queryset = queryset.filter(transaction_date__gte=data['start_date'])
            
            if data.get('end_date'):
                queryset = queryset.filter(transaction_date__lte=data['end_date'])
            
            if data.get('min_amount') is not None:
                queryset = queryset.filter(unit_cost__gte=data['min_amount'])
            
            if data.get('max_amount') is not None:
                queryset = queryset.filter(unit_cost__lte=data['max_amount'])
            
            if data.get('search'):
                search_term = data['search']
                queryset = queryset.filter(
                    Q(item__name__icontains=search_term) |
                    Q(item__sku__icontains=search_term) |
                    Q(note__icontains=search_term)
                )
        
        return queryset.order_by('-transaction_date', '-id')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_form'] = TransactionSearchForm(self.request.GET, user=self.request.user)
        
        # Calculate summary statistics
        transactions = self.get_queryset()
        context['total_transactions'] = transactions.count()
        context['total_value'] = transactions.aggregate(
            total=Sum('quantity') * Sum('unit_cost')
        )['total'] or 0
        
        # Transaction type breakdown
        context['type_breakdown'] = transactions.values('transaction_type').annotate(
            count=Count('id'),
            total_value=Sum('quantity') * Sum('unit_cost')
        ).order_by('-count')
        
        return context

class TransactionCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    """Create a new inventory transaction"""
    model = InventoryTransaction
    form_class = InventoryTransactionForm
    template_name = 'inventory/transactions/create.html'
    success_url = reverse_lazy('inventory:transaction_list')
    success_message = "Transaction created successfully!"
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs
    
    def form_valid(self, form):
        form.instance.user = self.request.user
        
        # Get the item to update its quantity
        item = form.instance.item
        quantity = form.instance.quantity
        transaction_type = form.instance.transaction_type
        
        # Calculate new quantity based on transaction type
        if transaction_type in ['PURCHASE', 'ADJUSTMENT']:
            # For purchases and positive adjustments, add to quantity
            if transaction_type == 'ADJUSTMENT' and quantity < 0:
                new_quantity = max(0, item.quantity + quantity)  # Don't go below zero
            else:
                new_quantity = item.quantity + quantity
        else:
            # For sales, disposals, tender sales, subtract from quantity
            new_quantity = max(0, item.quantity - quantity)
        
        # Update item quantity
        old_quantity = item.quantity
        item.quantity = new_quantity
        item.save()
        
        # Create history record
        InventoryHistory.objects.create(
            item=item,
            action=transaction_type,
            quantity_before=old_quantity,
            quantity_after=new_quantity,
            note=f"Transaction: {form.instance.get_transaction_type_display()}. {form.instance.note}",
            user=self.request.user
        )
        
        return super().form_valid(form)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class TransactionDetailView(LoginRequiredMixin, DetailView):
    """View transaction details"""
    model = InventoryTransaction
    template_name = 'inventory/transactions/detail.html'
    context_object_name = 'transaction'
    
    def get_queryset(self):
        return InventoryTransaction.objects.filter(
            item__user=self.request.user
        ).select_related('item', 'item__category', 'item__unit', 'user')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class TransactionUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    """Update an existing transaction"""
    model = InventoryTransaction
    form_class = InventoryTransactionForm
    template_name = 'inventory/transactions/create.html'
    success_message = "Transaction updated successfully!"
    
    def get_queryset(self):
        return InventoryTransaction.objects.filter(item__user=self.request.user)
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs
    
    def get_success_url(self):
        return reverse_lazy('inventory:transaction_detail', kwargs={'pk': self.object.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        context['is_update'] = True
        return context

class TransactionDeleteView(LoginRequiredMixin, DeleteView):
    """Delete a transaction"""
    model = InventoryTransaction
    template_name = 'inventory/transactions/confirm_delete.html'
    success_url = reverse_lazy('inventory:transaction_list')
    context_object_name = 'transaction'
    
    def get_queryset(self):
        return InventoryTransaction.objects.filter(item__user=self.request.user)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context
    
    def form_valid(self, form):
        # This is complex - we need to reverse the transaction effect
        transaction = self.object
        item = transaction.item
        
        # Reverse the transaction effect
        if transaction.transaction_type in ['PURCHASE', 'ADJUSTMENT']:
            if transaction.transaction_type == 'ADJUSTMENT' and transaction.quantity < 0:
                new_quantity = item.quantity - transaction.quantity  # Reverse subtraction
            else:
                new_quantity = max(0, item.quantity - transaction.quantity)
        else:
            new_quantity = item.quantity + transaction.quantity
        
        # Update item quantity
        old_quantity = item.quantity
        item.quantity = new_quantity
        item.save()
        
        # Create reversal history record
        InventoryHistory.objects.create(
            item=item,
            action='ADJUSTMENT',
            quantity_before=old_quantity,
            quantity_after=new_quantity,
            note=f"Transaction deleted: {transaction.get_transaction_type_display()} reversed. Original note: {transaction.note}",
            user=self.request.user
        )
        
        messages.success(self.request, "Transaction deleted and inventory adjusted successfully!")
        return super().form_valid(form)

class BulkTransactionImportView(LoginRequiredMixin, View):
    """Handle bulk transaction import from CSV"""
    template_name = 'inventory/transactions/bulk_import.html'
    
    def get(self, request):
        form = BulkTransactionForm()
        context = {
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)
    
    def post(self, request):
        form = BulkTransactionForm(request.POST, request.FILES)
        
        if form.is_valid():
            csv_file = request.FILES['csv_file']
            default_type = form.cleaned_data['default_transaction_type']
            skip_duplicates = form.cleaned_data['skip_duplicates']
            
            # Read CSV file
            try:
                decoded_file = csv_file.read().decode('utf-8')
                csv_reader = csv.DictReader(io.StringIO(decoded_file))
                
                success_count = 0
                error_count = 0
                errors = []
                
                for row_num, row in enumerate(csv_reader, start=2):  # Start at 2 for header row
                    try:
                        # Get or create item by SKU
                        item_sku = row.get('item_sku', '').strip()
                        if not item_sku:
                            errors.append(f"Row {row_num}: Missing item SKU")
                            error_count += 1
                            continue
                        
                        try:
                            item = InventoryItem.objects.get(sku=item_sku, user=request.user)
                        except InventoryItem.DoesNotExist:
                            errors.append(f"Row {row_num}: Item with SKU '{item_sku}' not found")
                            error_count += 1
                            continue
                        
                        # Parse transaction data
                        transaction_type = row.get('transaction_type', default_type)
                        if transaction_type not in dict(InventoryTransaction.TRANSACTION_TYPE_CHOICES):
                            errors.append(f"Row {row_num}: Invalid transaction type '{transaction_type}'")
                            error_count += 1
                            continue
                        
                        try:
                            quantity = int(row.get('quantity', 0))
                            if quantity <= 0:
                                raise ValueError("Quantity must be positive")
                        except (ValueError, TypeError):
                            errors.append(f"Row {row_num}: Invalid quantity '{row.get('quantity')}'")
                            error_count += 1
                            continue
                        
                        try:
                            unit_cost = float(row.get('unit_cost', 0))
                            if unit_cost < 0:
                                raise ValueError("Unit cost cannot be negative")
                        except (ValueError, TypeError):
                            errors.append(f"Row {row_num}: Invalid unit cost '{row.get('unit_cost')}'")
                            error_count += 1
                            continue
                        
                        # Parse date
                        date_str = row.get('transaction_date', '')
                        try:
                            if date_str:
                                transaction_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                            else:
                                transaction_date = datetime.now().date()
                        except ValueError:
                            errors.append(f"Row {row_num}: Invalid date format '{date_str}'")
                            error_count += 1
                            continue
                        
                        note = row.get('note', '')
                        
                        # Check for duplicates if requested
                        if skip_duplicates:
                            duplicate = InventoryTransaction.objects.filter(
                                item=item,
                                transaction_type=transaction_type,
                                quantity=quantity,
                                unit_cost=unit_cost,
                                transaction_date=transaction_date
                            ).exists()
                            
                            if duplicate:
                                errors.append(f"Row {row_num}: Duplicate transaction skipped")
                                continue
                        
                        # Create transaction
                        old_quantity = item.quantity
                        transaction = InventoryTransaction.objects.create(
                            item=item,
                            transaction_type=transaction_type,
                            quantity=quantity,
                            unit_cost=unit_cost,
                            transaction_date=transaction_date,
                            note=note,
                            user=request.user
                        )
                        
                        # Update item quantity
                        if transaction_type in ['PURCHASE', 'ADJUSTMENT']:
                            if transaction_type == 'ADJUSTMENT' and quantity < 0:
                                new_quantity = max(0, item.quantity + quantity)
                            else:
                                new_quantity = item.quantity + quantity
                        else:
                            new_quantity = max(0, item.quantity - quantity)
                        
                        item.quantity = new_quantity
                        item.save()
                        
                        # Create history record
                        InventoryHistory.objects.create(
                            item=item,
                            action=transaction_type,
                            quantity_before=old_quantity,
                            quantity_after=new_quantity,
                            note=f"Bulk import: {transaction.get_transaction_type_display()}. {note}",
                            user=request.user
                        )
                        
                        success_count += 1
                        
                    except Exception as e:
                        errors.append(f"Row {row_num}: {str(e)}")
                        error_count += 1
                
                if success_count > 0:
                    messages.success(request, f"Successfully imported {success_count} transactions!")
                if error_count > 0:
                    messages.warning(request, f"Failed to import {error_count} transactions. See details below.")
                
                context = {
                    'form': form,
                    'app_name': 'Inventory',
                    'success_count': success_count,
                    'error_count': error_count,
                    'errors': errors
                }
                return render(request, self.template_name, context)
                
            except UnicodeDecodeError:
                messages.error(request, "Invalid file format. Please upload a valid CSV file.")
            except Exception as e:
                messages.error(request, f"Error processing file: {str(e)}")
        
        context = {
            'form': form,
            'app_name': 'Inventory'
        }
        return render(request, self.template_name, context)

# AJAX Views for dynamic functionality
@login_required
def get_item_stock_info(request, item_id):
    """Get current stock information for an item"""
    try:
        item = InventoryItem.objects.get(pk=item_id, user=request.user)
        return JsonResponse({
            'success': True,
            'current_quantity': item.quantity,
            'reorder_level': item.reorder_level,
            'unit': item.unit.abbreviation if item.unit else 'N/A'
        })
    except InventoryItem.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Item not found'})

@login_required
def transaction_summary_api(request):
    """API endpoint for transaction summary data"""
    transactions = InventoryTransaction.objects.filter(
        item__user=request.user
    ).select_related('item')
    
    # Filter by date range if provided
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    if start_date:
        try:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            transactions = transactions.filter(transaction_date__gte=start_date)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
            transactions = transactions.filter(transaction_date__lte=end_date)
        except ValueError:
            pass
    
    # Calculate summary
    summary = transactions.aggregate(
        total_transactions=Count('id'),
        total_quantity=Sum('quantity'),
        total_value=Sum('quantity') * Sum('unit_cost')
    )
    
    # Breakdown by type
    type_breakdown = transactions.values('transaction_type').annotate(
        count=Count('id'),
        total_quantity=Sum('quantity'),
        total_value=Sum('quantity') * Sum('unit_cost')
    ).order_by('-count')
    
    return JsonResponse({
        'summary': summary,
        'type_breakdown': list(type_breakdown)
    })


# ============================================================================
# VEHICLE MAINTENANCE VIEWS
# ============================================================================

class VehicleMaintenanceListView(LoginRequiredMixin, ListView):
    model = VehicleMaintenance
    template_name = 'inventory/maintenance/maintenance_list.html'
    context_object_name = 'maintenance_records'
    paginate_by = 20
    
    def get_queryset(self):
        queryset = VehicleMaintenance.objects.filter(
            item__user=self.request.user
        ).select_related('item', 'item__category').order_by('-service_date')
        
        # Filter by item if provided
        item_id = self.request.GET.get('item_id')
        if item_id:
            queryset = queryset.filter(item_id=item_id)
        
        # Filter by maintenance type
        maintenance_type = self.request.GET.get('maintenance_type')
        if maintenance_type:
            queryset = queryset.filter(maintenance_type=maintenance_type)
        
        # Filter by scheduled maintenance
        is_scheduled = self.request.GET.get('is_scheduled')
        if is_scheduled:
            queryset = queryset.filter(is_scheduled=True)
        
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        context['maintenance_types'] = VehicleMaintenance.MAINTENANCE_TYPE_CHOICES
        context['items'] = InventoryItem.objects.filter(
            user=self.request.user,
            category__is_vehicle_related=True
        )
        return context

class VehicleMaintenanceCreateView(LoginRequiredMixin, CreateView):
    model = VehicleMaintenance
    template_name = 'inventory/maintenance/maintenance_form.html'
    fields = [
        'item', 'maintenance_type', 'service_date', 'cost', 
        'service_provider', 'description', 'odometer_reading',
        'is_scheduled', 'cadence', 'interval_days'
    ]
    success_url = reverse_lazy('inventory:maintenance_list')
    
    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # Only show vehicle-related items
        form.fields['item'].queryset = InventoryItem.objects.filter(
            user=self.request.user,
            category__is_vehicle_related=True
        )
        return form
    
    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, 'Maintenance record created successfully!')
        return super().form_valid(form)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class VehicleMaintenanceUpdateView(LoginRequiredMixin, UpdateView):
    model = VehicleMaintenance
    template_name = 'inventory/maintenance/maintenance_form.html'
    fields = [
        'item', 'maintenance_type', 'service_date', 'cost', 
        'service_provider', 'description', 'odometer_reading',
        'is_scheduled', 'cadence', 'interval_days'
    ]
    success_url = reverse_lazy('inventory:maintenance_list')
    
    def get_queryset(self):
        return VehicleMaintenance.objects.filter(item__user=self.request.user)
    
    def form_valid(self, form):
        messages.success(self.request, 'Maintenance record updated successfully!')
        return super().form_valid(form)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        context['is_update'] = True
        return context

class VehicleMaintenanceDetailView(LoginRequiredMixin, DetailView):
    model = VehicleMaintenance
    template_name = 'inventory/maintenance/maintenance_detail.html'
    context_object_name = 'maintenance'
    
    def get_queryset(self):
        return VehicleMaintenance.objects.filter(item__user=self.request.user)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class VehicleMaintenanceDeleteView(LoginRequiredMixin, DeleteView):
    model = VehicleMaintenance
    template_name = 'inventory/maintenance/maintenance_confirm_delete.html'
    success_url = reverse_lazy('inventory:maintenance_list')
    
    def get_queryset(self):
        return VehicleMaintenance.objects.filter(item__user=self.request.user)
    
    def form_valid(self, form):
        messages.success(self.request, 'Maintenance record deleted successfully!')
        return super().form_valid(form)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

@login_required
def upcoming_maintenance_view(request):
    """View for upcoming maintenance alerts"""
    today = date.today()
    upcoming_maintenance = VehicleMaintenance.objects.filter(
        item__user=request.user,
        next_service_date__gte=today,
        next_service_date__lte=today + timedelta(days=30)
    ).select_related('item').order_by('next_service_date')
    
    overdue_maintenance = VehicleMaintenance.objects.filter(
        item__user=request.user,
        next_service_date__lt=today
    ).select_related('item').order_by('next_service_date')
    
    context = {
        'upcoming_maintenance': upcoming_maintenance,
        'overdue_maintenance': overdue_maintenance,
        'app_name': 'Inventory'
    }
    return render(request, 'inventory/maintenance/upcoming_maintenance.html', context)

# ============================================================================
# BID ITEM VIEWS
# ============================================================================

class BidItemListView(LoginRequiredMixin, ListView):
    model = BidItem
    template_name = 'inventory/bid/biditem_list.html'
    context_object_name = 'bid_items'
    paginate_by = 20
    
    def get_queryset(self):
        return BidItem.objects.filter(
            bid__tender__user=self.request.user
        ).select_related('bid', 'item').order_by('-bid__submission_date')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class BidItemCreateView(LoginRequiredMixin, CreateView):
    model = BidItem
    form_class = BidItemForm
    template_name = 'inventory/bid/biditem_form.html'
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs
    
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Bid item added successfully!')
        return response
    
    def get_success_url(self):
        return reverse_lazy('inventory:tender_detail', kwargs={'pk': self.object.bid.tender.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class BidItemUpdateView(LoginRequiredMixin, UpdateView):
    model = BidItem
    form_class = BidItemForm
    template_name = 'inventory/bid/biditem_form.html'
    
    def get_queryset(self):
        return BidItem.objects.filter(bid__tender__user=self.request.user)
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs
    
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Bid item updated successfully!')
        return response
    
    def get_success_url(self):
        return reverse_lazy('inventory:tender_detail', kwargs={'pk': self.object.bid.tender.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        context['is_update'] = True
        return context

class BidItemDeleteView(LoginRequiredMixin, DeleteView):
    model = BidItem
    template_name = 'inventory/bid/biditem_confirm_delete.html'
    
    def get_queryset(self):
        return BidItem.objects.filter(bid__tender__user=self.request.user)
    
    def form_valid(self, form):
        tender_pk = self.object.bid.tender.pk
        messages.success(self.request, 'Bid item deleted successfully!')
        response = super().form_valid(form)
        return response
    
    def get_success_url(self):
        return reverse_lazy('inventory:tender_detail', kwargs={'pk': self.object.bid.tender.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

# ============================================================================
# NOTIFICATION VIEWS
# ============================================================================

class NotificationListView(LoginRequiredMixin, ListView):
    model = Notification
    template_name = 'inventory/notifications/notification_list.html'
    context_object_name = 'notifications'
    paginate_by = 20
    
    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).order_by('-created_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        context['unread_count'] = Notification.objects.filter(
            user=self.request.user, 
            is_read=False
        ).count()
        return context

@login_required
def mark_notification_read(request, pk):
    """Mark a notification as read"""
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    notification.is_read = True
    notification.save()
    
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    
    return redirect('inventory:notification_list')

@login_required
def mark_all_notifications_read(request):
    """Mark all notifications as read"""
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    
    messages.success(request, 'All notifications marked as read!')
    return redirect('inventory:notification_list')

@login_required
def notification_count_api(request):
    """API endpoint for unread notification count"""
    count = Notification.objects.filter(user=request.user, is_read=False).count()
    return JsonResponse({'unread_count': count})

# ============================================================================
# OFFICER CHECKLIST CRUD VIEWS
# ============================================================================

class OfficerChecklistListView(LoginRequiredMixin, ListView):
    model = OfficerChecklist
    template_name = 'inventory/checklist/checklist_list.html'
    context_object_name = 'checklists'
    paginate_by = 20
    
    def get_queryset(self):
        if self.request.user.is_staff:
            # Staff can see all checklists
            return OfficerChecklist.objects.all().select_related('officer', 'created_by').order_by('-created_at')
        else:
            # Regular users can only see their own checklists
            return OfficerChecklist.objects.filter(
                officer=self.request.user
            ).select_related('officer', 'created_by').order_by('-created_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class OfficerChecklistCreateView(LoginRequiredMixin, CreateView):
    model = OfficerChecklist
    template_name = 'inventory/checklist/checklist_form.html'
    fields = ['officer', 'reason', 'notes']
    
    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        
        # Initialize checklist with officer's assets
        self.object.initiate_checklist()
        
        messages.success(self.request, f'Checklist created for {self.object.officer.get_full_name()}!')
        return response
    
    def get_success_url(self):
        return reverse_lazy('inventory:checklist_detail', kwargs={'pk': self.object.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

class OfficerChecklistDetailView(LoginRequiredMixin, DetailView):
    model = OfficerChecklist
    template_name = 'inventory/checklist/checklist_detail.html'
    context_object_name = 'checklist'
    
    def get_queryset(self):
        if self.request.user.is_staff:
            return OfficerChecklist.objects.all().select_related('officer', 'created_by')
        else:
            return OfficerChecklist.objects.filter(officer=self.request.user).select_related('officer', 'created_by')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        checklist = self.object
        
        # Get checklist items with detailed information
        context['checklist_items'] = InventoryItem.generate_officer_asset_checklist(checklist.officer)
        context['can_submit'] = self.request.user == checklist.officer and checklist.status in ['PENDING', 'REJECTED']
        context['can_review'] = self.request.user.is_staff and checklist.status == 'SUBMITTED'
        context['can_mark_for_disposal'] = self.request.user.is_staff and checklist.status in ['PENDING', 'SUBMITTED', 'REJECTED']
        context['disposal_reasons'] = InventoryItem.DISPOSAL_REASON_CHOICES
        context['app_name'] = 'Inventory'
        
        return context

class OfficerChecklistUpdateView(LoginRequiredMixin, UpdateView):
    model = OfficerChecklist
    template_name = 'inventory/checklist/checklist_form.html'
    fields = ['reason', 'notes']
    
    def get_queryset(self):
        if self.request.user.is_staff:
            return OfficerChecklist.objects.all()
        else:
            return OfficerChecklist.objects.filter(created_by=self.request.user)
    
    def form_valid(self, form):
        messages.success(self.request, 'Checklist updated successfully!')
        return super().form_valid(form)
    
    def get_success_url(self):
        return reverse_lazy('inventory:checklist_detail', kwargs={'pk': self.object.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        context['is_update'] = True
        return context

class OfficerChecklistDeleteView(LoginRequiredMixin, DeleteView):
    model = OfficerChecklist
    template_name = 'inventory/checklist/checklist_confirm_delete.html'
    success_url = reverse_lazy('inventory:checklist_list')
    
    def get_queryset(self):
        if self.request.user.is_staff:
            return OfficerChecklist.objects.all()
        else:
            return OfficerChecklist.objects.filter(created_by=self.request.user)
    
    def form_valid(self, form):
        messages.success(self.request, 'Checklist deleted successfully!')
        return super().form_valid(form)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

# ============================================================================
# INVENTORY HISTORY VIEWS
# ============================================================================

class InventoryHistoryListView(LoginRequiredMixin, ListView):
    model = InventoryHistory
    template_name = 'inventory/history/history_list.html'
    context_object_name = 'history_entries'
    paginate_by = 50
    
    def get_queryset(self):
        queryset = InventoryHistory.objects.filter(
            item__user=self.request.user
        ).select_related('item', 'user', 'tender', 'maintenance_record', 'checklist').order_by('-timestamp')
        
        # Filter by item if provided
        item_id = self.request.GET.get('item_id')
        if item_id:
            queryset = queryset.filter(item_id=item_id)
        
        # Filter by action type
        action = self.request.GET.get('action')
        if action:
            queryset = queryset.filter(action=action)
        
        # Filter by date range
        start_date = self.request.GET.get('start_date')
        end_date = self.request.GET.get('end_date')
        if start_date:
            try:
                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
                queryset = queryset.filter(timestamp__date__gte=start_date)
            except ValueError:
                pass
        if end_date:
            try:
                end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
                queryset = queryset.filter(timestamp__date__lte=end_date)
            except ValueError:
                pass
        
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        context['action_choices'] = InventoryHistory.ACTION_CHOICES
        context['items'] = InventoryItem.objects.filter(user=self.request.user)
        return context

class InventoryHistoryDetailView(LoginRequiredMixin, DetailView):
    model = InventoryHistory
    template_name = 'inventory/history/history_detail.html'
    context_object_name = 'history_entry'
    
    def get_queryset(self):
        return InventoryHistory.objects.filter(item__user=self.request.user).select_related(
            'item', 'user', 'tender', 'maintenance_record', 'checklist'
        )
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

# ============================================================================
# REPORT GENERATION VIEWS
# ============================================================================

class ReportDashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/reports/report_dashboard.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        
        # Basic inventory stats
        items = InventoryItem.objects.filter(user=self.request.user, is_deleted=False)
        context['total_items'] = items.count()
        context['total_quantity'] = items.aggregate(Sum('quantity'))['quantity__sum'] or 0
        context['total_cost_value'] = items.aggregate(Sum('cost_price'))['cost_price__sum'] or 0
        context['total_selling_value'] = items.aggregate(Sum('selling_price'))['selling_price__sum'] or 0
        
        # Tender stats
        context['items_on_tender'] = items.filter(tender_status='ON_TENDER').count()
        context['tender_eligible_items'] = items.filter(tender_eligibility='ELIGIBLE').count()
        
        # Maintenance stats
        context['upcoming_maintenance'] = VehicleMaintenance.objects.filter(
            item__user=self.request.user,
            next_service_date__gte=date.today(),
            next_service_date__lte=date.today() + timedelta(days=30)
        ).count()
        
        return context

@login_required
def generate_inventory_summary_report(request):
    """Generate and display inventory summary report"""
    report_data = InventoryItem.generate_inventory_summary_report(request.user)
    
    context = {
        'report': report_data,
        'app_name': 'Inventory',
        'report_date': date.today()
    }
    return render(request, 'inventory/reports/inventory_summary.html', context)

@login_required
def generate_low_stock_report(request):
    """Generate and display low stock report"""
    report_data = InventoryItem.generate_low_stock_report(request.user)
    
    context = {
        'low_stock_items': report_data,
        'app_name': 'Inventory',
        'report_date': date.today()
    }
    return render(request, 'inventory/reports/low_stock_report.html', context)

@login_required
def generate_tender_status_report(request):
    """Generate and display tender status report"""
    report_data = InventoryItem.generate_tender_status_report(request.user)
    
    context = {
        'tender_items': report_data,
        'app_name': 'Inventory',
        'report_date': date.today()
    }
    return render(request, 'inventory/reports/tender_status_report.html', context)

@login_required
def generate_valuation_report(request):
    """Generate and display inventory valuation report"""
    report_data = InventoryItem.generate_valuation_report(request.user)
    
    context = {
        'report': report_data,
        'app_name': 'Inventory',
        'report_date': date.today()
    }
    return render(request, 'inventory/reports/valuation_report.html', context)

@login_required
def generate_maintenance_report(request):
    """Generate and display maintenance report"""
    report_data = InventoryItem.generate_maintenance_report(request.user)
    
    context = {
        'maintenance_data': report_data,
        'app_name': 'Inventory',
        'report_date': date.today()
    }
    return render(request, 'inventory/reports/maintenance_report.html', context)

@login_required
def export_report_csv(request, report_type):
    """Export various reports as CSV"""
    response = HttpResponse(content_type='text/csv')
    filename = f"{report_type}_report_{date.today()}.csv"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    
    writer = csv.writer(response)
    
    if report_type == 'inventory_summary':
        report_data = InventoryItem.generate_inventory_summary_report(request.user)
        writer.writerow(['Category', 'Item Count', 'Total Quantity', 'Total Cost', 'Total Selling Price'])
        for category in report_data['by_category']:
            writer.writerow([
                category['category__name'] or 'Uncategorized',
                category['item_count'],
                category['total_quantity'],
                category['total_cost'],
                category['total_selling']
            ])
    
    elif report_type == 'low_stock':
        report_data = InventoryItem.generate_low_stock_report(request.user)
        writer.writerow(['SKU', 'Name', 'Category', 'Quantity', 'Reorder Level', 'Location', 'Unit'])
        for item in report_data:
            writer.writerow([
                item['sku'],
                item['name'],
                item['category'],
                item['quantity'],
                item['reorder_level'],
                item['location'],
                item['unit']
            ])
    
    elif report_type == 'tender_status':
        report_data = InventoryItem.generate_tender_status_report(request.user)
        writer.writerow(['SKU', 'Name', 'Category', 'Tender Status', 'Tender Number', 'Reserve Price', 'Sale Price', 'Buyer'])
        for item in report_data:
            writer.writerow([
                item['sku'],
                item['name'],
                item['category'],
                item['tender_status'],
                item['tender_number'],
                item['tender_reserve_price'],
                item['tender_sale_price'],
                item['tender_buyer']
            ])
    
    return response

# ============================================================================
# DOCUMENTATION VIEWS
# ============================================================================

class DocumentationView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/documentation.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'
        return context

def documentation_pdf_view(request):
    """Generate PDF documentation"""
    import io

    from django.http import HttpResponse
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    # Create the PDF object
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()

    # Create custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        alignment=TA_CENTER,
        textColor=colors.darkblue
    )

    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=18,
        spaceAfter=20,
        textColor=colors.darkgreen
    )

    subheading_style = ParagraphStyle(
        'CustomSubheading',
        parent=styles['Heading3'],
        fontSize=14,
        spaceAfter=15,
        textColor=colors.darkred
    )

    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=11,
        spaceAfter=12
    )

    # Build PDF content
    content = []

    # Title page
    content.append(Paragraph("Inventory Management System", title_style))
    content.append(Paragraph("Complete Documentation & User Manual", heading_style))
    content.append(Paragraph(f"Version 2.0 | Generated on {timezone.now().strftime('%B %d, %Y')}", normal_style))
    content.append(PageBreak())

    # Table of contents
    content.append(Paragraph("Table of Contents", title_style))

    toc_data = [
        ["Section", "Page"],
        ["Overview", "1"],
        ["Installation", "2"],
        ["Configuration", "3"],
        ["Inventory Management", "4"],
        ["Tender System", "5"],
        ["Maintenance Tracking", "6"],
        ["Reporting & Analytics", "7"],
        ["Notifications", "8"],
        ["API Endpoints", "9"],
        ["Troubleshooting", "10"],
        ["FAQ", "11"]
    ]

    toc_table = Table(toc_data, colWidths=[4*inch, 2*inch])
    toc_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 14),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))

    content.append(toc_table)
    content.append(PageBreak())

    # Overview section
    content.append(Paragraph("1. Overview", title_style))
    content.append(Paragraph("The Inventory Management System is a comprehensive solution designed for organizations to efficiently manage their inventory, track assets, handle tender processes, and maintain detailed records of all activities.", normal_style))

    # Key features
    content.append(Paragraph("Key Features:", subheading_style))
    features = [
        "Real-time inventory tracking",
        "Automated tender management",
        "Vehicle maintenance scheduling",
        "Comprehensive reporting",
        "Officer accountability checklists",
        "Activity history tracking"
    ]

    for feature in features:
        content.append(Paragraph(f"• {feature}", normal_style))

    content.append(Spacer(1, 12))

    # Installation section
    content.append(PageBreak())
    content.append(Paragraph("2. Installation", title_style))
    content.append(Paragraph("System Requirements:", subheading_style))

    requirements = [
        "Python 3.8 or higher",
        "Django 4.0 or higher",
        "PostgreSQL or SQLite database",
        "2GB RAM minimum"
    ]

    for req in requirements:
        content.append(Paragraph(f"• {req}", normal_style))

    content.append(Paragraph("Installation Steps:", subheading_style))
    steps = [
        "1. Clone the repository",
        "2. Install dependencies with pip install -r requirements.txt",
        "3. Configure environment variables",
        "4. Run migrations with python manage.py migrate",
        "5. Start the server with python manage.py runserver"
    ]

    for step in steps:
        content.append(Paragraph(step, normal_style))

    # Add more sections...
    content.append(PageBreak())
    content.append(Paragraph("3. Inventory Management", title_style))
    content.append(Paragraph("Core inventory tracking and management features allow you to:", normal_style))

    inventory_features = [
        "Add, edit, and delete inventory items",
        "Track quantities and locations",
        "Monitor stock levels and reorder points",
        "Organize items by categories",
        "Manage suppliers and vendors"
    ]

    for feature in inventory_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Tender system section
    content.append(PageBreak())
    content.append(Paragraph("4. Tender System", title_style))
    content.append(Paragraph("The tender system enables efficient asset disposal through:", normal_style))

    tender_features = [
        "Create tenders with multiple items",
        "Set reserve prices and bidding timelines",
        "Collect and manage bids from vendors",
        "Evaluate and select winning bids",
        "Track tender performance and outcomes"
    ]

    for feature in tender_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Maintenance tracking section
    content.append(PageBreak())
    content.append(Paragraph("5. Maintenance Tracking", title_style))
    content.append(Paragraph("Vehicle and equipment maintenance management includes:", normal_style))

    maintenance_features = [
        "Schedule recurring maintenance",
        "Track service costs and providers",
        "Monitor maintenance history",
        "Set up automated reminders",
        "Generate maintenance reports"
    ]

    for feature in maintenance_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Reporting section
    content.append(PageBreak())
    content.append(Paragraph("6. Reporting & Analytics", title_style))
    content.append(Paragraph("Comprehensive reporting tools provide:", normal_style))

    reporting_features = [
        "Inventory summary reports",
        "Low stock alerts and recommendations",
        "Valuation and depreciation analysis",
        "Tender performance tracking",
        "Maintenance cost analysis",
        "Export options (CSV, PDF)"
    ]

    for feature in reporting_features:
        content.append(Paragraph(f"• {feature}", normal_style))

    # Generate PDF
    doc.build(content)

    # Return PDF response
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="inventory_system_documentation_{timezone.now().strftime("%Y%m%d")}.pdf"'

    return response

# ============================================================================
# AJAX AND API VIEWS FOR DYNAMIC FUNCTIONALITY
# ============================================================================

@login_required
def get_item_depreciation_data(request, item_id):
    """Get depreciation data for a specific item"""
    try:
        item = InventoryItem.objects.get(pk=item_id, user=request.user)
        depreciation_data = item.calculate_depreciated_value()
        annual_depreciation = item.calculate_annual_depreciation()

        return JsonResponse({
            'success': True,
            'depreciated_value': float(depreciation_data['depreciated_value']),
            'accumulated_depreciation': float(depreciation_data['accumulated_depreciation']),
            'remaining_life_years': float(depreciation_data['remaining_life_years']),
            'annual_depreciation': float(annual_depreciation['annual_depreciation']) if annual_depreciation['annual_depreciation'] else 0,
            'is_fully_depreciated': depreciation_data['is_fully_depreciated']
        })
    except InventoryItem.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Item not found'})

@login_required
def quick_item_disposal(request, item_id):
    """Quick disposal of an item via AJAX"""
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        try:
            item = InventoryItem.objects.get(pk=item_id, user=request.user)
            reason = request.POST.get('reason')
            notes = request.POST.get('notes', '')

            item.mark_for_disposal(reason=reason, notes=notes, user=request.user)

            return JsonResponse({
                'success': True,
                'message': f'Item {item.name} marked for disposal successfully!',
                'new_status': item.get_asset_status_display()
            })
        except InventoryItem.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Item not found'})
        except ValueError as e:
            return JsonResponse({'success': False, 'error': str(e)})

    return JsonResponse({'success': False, 'error': 'Invalid request'})

@login_required
def schedule_maintenance_ajax(request, item_id):
    """Schedule maintenance via AJAX"""
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        try:
            item = InventoryItem.objects.get(pk=item_id, user=request.user)

            maintenance_type = request.POST.get('maintenance_type')
            cadence = request.POST.get('cadence')
            service_date = request.POST.get('service_date') or date.today()
            description = request.POST.get('description', '')

            # Convert string date to date object
            if isinstance(service_date, str):
                service_date = datetime.strptime(service_date, '%Y-%m-%d').date()

            maintenance = item.schedule_maintenance(
                maintenance_type=maintenance_type,
                cadence=cadence,
                start_date=service_date,
                description=description
            )

            return JsonResponse({
                'success': True,
                'message': 'Maintenance scheduled successfully!',
                'maintenance_id': maintenance.id,
                'next_service_date': maintenance.next_service_date.isoformat() if maintenance.next_service_date else None
            })
        except InventoryItem.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Item not found'})
        except ValueError as e:
            return JsonResponse({'success': False, 'error': str(e)})

    return JsonResponse({'success': False, 'error': 'Invalid request'})

# ============================================================================
# WORKFLOW GUIDANCE VIEWS (NEW)
# ============================================================================

class WorkflowGuideView(LoginRequiredMixin, TemplateView):
    """Main workflow guidance and quick access dashboard"""
    template_name = 'inventory/workflow/workflow_guide.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'

        # Get user's role-based workflow
        user = self.request.user
        if user.is_staff:
            context['workflow'] = self.get_admin_workflow()
        else:
            context['workflow'] = self.get_user_workflow()

        return context

    def get_admin_workflow(self):
        return {
            'role': 'Administrator',
            'phases': [
                {
                    'name': 'System Management',
                    'steps': [
                        {
                            'title': 'User Management',
                            'description': 'Manage user accounts and permissions',
                            'url': '#',
                            'completed': True
                        },
                        {
                            'title': 'System Configuration',
                            'description': 'Configure system settings and preferences',
                            'url': '#',
                            'completed': True
                        }
                    ]
                },
                {
                    'name': 'Inventory Oversight',
                    'steps': [
                        {
                            'title': 'Review All Items',
                            'description': 'Monitor all inventory items and their status',
                            'url': reverse_lazy('inventory:item_list'),
                            'completed': InventoryItem.objects.exists()
                        },
                        {
                            'title': 'Check Tender Status',
                            'description': 'Review active tenders and bids',
                            'url': reverse_lazy('inventory:tender_list'),
                            'completed': Tender.objects.exists()
                        }
                    ]
                }
            ]
        }

    def get_user_workflow(self):
        return {
            'role': 'Inventory Manager',
            'phases': [
                {
                    'name': 'Daily Inventory Operations',
                    'steps': [
                        {
                            'title': 'Review Dashboard',
                            'description': 'Check inventory status and alerts',
                            'url': reverse_lazy('inventory:dashboard'),
                            'completed': True  # Always completed if accessing
                        },
                        {
                            'title': 'Update Stock Levels',
                            'description': 'Add new items or update existing inventory',
                            'url': reverse_lazy('inventory:item_create'),
                            'completed': InventoryItem.objects.filter(user=self.request.user).exists()
                        }
                    ]
                },
                {
                    'name': 'Asset Management',
                    'steps': [
                        {
                            'title': 'Review Assigned Assets',
                            'description': 'Check assets assigned to officers',
                            'url': reverse_lazy('inventory:checklist_list'),
                            'completed': OfficerChecklist.objects.filter(created_by=self.request.user).exists()
                        }
                    ]
                }
            ]
        }

class QuickAccessDashboardView(LoginRequiredMixin, TemplateView):
    """Quick access dashboard for common tasks"""
    template_name = 'inventory/workflow/quick_access.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'

        # Quick access items based on user role
        user = self.request.user
        if user.is_staff:
            context['quick_access_items'] = [
                {
                    'title': 'Add New Item',
                    'description': 'Add item to inventory',
                    'url': reverse_lazy('inventory:item_create'),
                    'icon': 'fas fa-plus',
                    'color': 'blue'
                },
                {
                    'title': 'Create Tender',
                    'description': 'Start new tender process',
                    'url': reverse_lazy('inventory:tender_create'),
                    'icon': 'fas fa-gavel',
                    'color': 'purple'
                },
                {
                    'title': 'View Reports',
                    'description': 'Access all reports',
                    'url': reverse_lazy('inventory:report_dashboard'),
                    'icon': 'fas fa-chart-bar',
                    'color': 'green'
                },
                {
                    'title': 'Manage Users',
                    'description': 'User administration',
                    'url': '#',
                    'icon': 'fas fa-users',
                    'color': 'indigo'
                }
            ]
        else:
            context['quick_access_items'] = [
                {
                    'title': 'Add Item',
                    'description': 'Add new inventory item',
                    'url': reverse_lazy('inventory:item_create'),
                    'icon': 'fas fa-plus',
                    'color': 'blue'
                },
                {
                    'title': 'View Inventory',
                    'description': 'Browse all items',
                    'url': reverse_lazy('inventory:item_list'),
                    'icon': 'fas fa-list',
                    'color': 'green'
                },
                {
                    'title': 'Check Maintenance',
                    'description': 'Review maintenance schedules',
                    'url': reverse_lazy('inventory:maintenance_list'),
                    'icon': 'fas fa-wrench',
                    'color': 'yellow'
                },
                {
                    'title': 'View Reports',
                    'description': 'Access reports and analytics',
                    'url': reverse_lazy('inventory:report_dashboard'),
                    'icon': 'fas fa-chart-bar',
                    'color': 'purple'
                }
            ]

        return context

class RoleBasedWorkflowAPIView(LoginRequiredMixin, View):
    """API view for role-based workflow data"""

    def get(self, request, role):
        if role == 'admin':
            workflow = self.get_admin_workflow()
        elif role == 'manager':
            workflow = self.get_manager_workflow()
        elif role == 'officer':
            workflow = self.get_officer_workflow()
        else:
            workflow = self.get_default_workflow()

        return JsonResponse(workflow)

    def get_admin_workflow(self):
        return {
            'role': 'Administrator',
            'phases': [
                {
                    'name': 'System Management',
                    'steps': [
                        {
                            'title': 'User Management',
                            'description': 'Manage user accounts and permissions',
                            'url': '#',
                            'completed': True
                        }
                    ]
                }
            ]
        }

    def get_manager_workflow(self):
        return {
            'role': 'Inventory Manager',
            'phases': [
                {
                    'name': 'Daily Inventory Operations',
                    'steps': [
                        {
                            'title': 'Review Dashboard',
                            'description': 'Check inventory status and alerts',
                            'url': reverse_lazy('inventory:dashboard'),
                            'completed': True
                        }
                    ]
                }
            ]
        }

    def get_officer_workflow(self):
        return {
            'role': 'Asset Officer',
            'phases': [
                {
                    'name': 'Asset Assignment & Management',
                    'steps': [
                        {
                            'title': 'Review Assigned Assets',
                            'description': 'Check assets assigned to you',
                            'url': reverse_lazy('inventory:item_list') + '?officer=' + str(self.request.user.id),
                            'completed': InventoryItem.objects.filter(officer=self.request.user).exists()
                        }
                    ]
                }
            ]
        }

    def get_default_workflow(self):
        return {
            'role': 'User',
            'phases': [
                {
                    'name': 'Getting Started',
                    'steps': [
                        {
                            'title': 'Complete Profile',
                            'description': 'Set up your user profile',
                            'url': '#',
                            'completed': True
                        }
                    ]
                }
            ]
        }

class WorkflowCompletionView(LoginRequiredMixin, View):
    """Mark workflow steps as completed"""

    def post(self, request, step_id):
        # Store completion in session or user profile
        completed_steps = request.session.get('completed_workflow_steps', [])
        if step_id not in completed_steps:
            completed_steps.append(step_id)
            request.session['completed_workflow_steps'] = completed_steps

        return JsonResponse({'success': True, 'completed_steps': completed_steps})

class TrainingMaterialsView(LoginRequiredMixin, TemplateView):
    """Training materials and documentation"""
    template_name = 'inventory/workflow/training_materials.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = 'Inventory'

        # Training materials by role
        context['training_materials'] = {
            'admin': [
                {'title': 'System Administration Guide', 'type': 'PDF', 'url': '#', 'description': 'Complete guide to system administration'},
                {'title': 'User Management Tutorial', 'type': 'Video', 'url': '#', 'description': 'How to manage users and permissions'},
            ],
            'manager': [
                {'title': 'Inventory Management Best Practices', 'type': 'PDF', 'url': '#', 'description': 'Best practices for inventory management'},
                {'title': 'Tender Process Guide', 'type': 'PDF', 'url': '#', 'description': 'Step-by-step tender management'},
            ],
            'officer': [
                {'title': 'Asset Management Guide', 'type': 'PDF', 'url': '#', 'description': 'How to manage assigned assets'},
                {'title': 'Checklist Completion Tutorial', 'type': 'Video', 'url': '#', 'description': 'Completing officer checklists'},
            ],
            'procurement': [
                {'title': 'Procurement Procedures', 'type': 'PDF', 'url': '#', 'description': 'Standard procurement procedures'},
                {'title': 'Supplier Management Guide', 'type': 'PDF', 'url': '#', 'description': 'Managing supplier relationships'},
            ]
        }

        return context


####### HELP VIEWS #######
class InventoryHelpView(LoginRequiredMixin, TemplateView):
    """Comprehensive help and reference guide for inventory management"""
    template_name = 'inventory/help/help_guide.html'

class DepreciationGuideView(LoginRequiredMixin, TemplateView):
    """Detailed depreciation guide"""
    template_name = 'inventory/help/depreciation_guide.html'

class TenderManagementGuideView(LoginRequiredMixin, TemplateView):
    """Tender management guide"""
    template_name = 'inventory/help/tender_guide.html'

class AssetClassificationGuideView(LoginRequiredMixin, TemplateView):
    """Asset classification and categorization guide"""
    template_name = 'inventory/help/asset_classification_guide.html'
