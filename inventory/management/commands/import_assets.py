import os
import re
from datetime import datetime
from decimal import Decimal

import pandas as pd
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.text import slugify

from .models import (
    Category,
    InventoryHistory,
    InventoryItem,
    Location,
    Office,
    Program,
    Supplier,
    Unit,
)


def extract_vehicle_registration(description):
    """Extract vehicle registration from description (e.g., 'Toyota Hiace Bus (EAG 590)' -> 'EAG 590')"""
    match = re.search(r'\((.*?)\)', description)
    return match.group(1) if match else ''

def import_assets_from_excel(file_path, user_id):
    """
    Import assets from an Excel file into the InventoryItem model with validation.
    
    Args:
        file_path (str): Path to the Excel file
        user_id (int): ID of the user performing the import
    
    Returns:
        dict: Summary of import results (success count, errors)
    """
    try:
        df = pd.read_excel(file_path)
    except Exception as e:
        return {'success_count': 0, 'errors': [f"Failed to read Excel file: {str(e)}"]}
    
    User = get_user_model()
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return {'success_count': 0, 'errors': [f"User with ID {user_id} not found"]}
    
    success_count = 0
    errors = []
    
    unit, _ = Unit.objects.get_or_create(
        user=user,
        name='Piece',
        abbreviation='pc'
    )
    
    with transaction.atomic():
        for index, row in df.iterrows():
            try:
                name = str(row.get('Name', '')).strip()
                description = str(row.get('Description', '')).strip()
                category_name = str(row.get('Category', 'OTHER')).strip().upper()
                program_name = str(row.get('Division/Section', '')).strip()
                office_name = str(row.get('Room', '')).strip()
                purchase_date = row.get('Date')
                supplier_name = str(row.get('Supplier', '')).strip()
                price = row.get('Price')
                quantity = row.get('Qty', 1)
                section = str(row.get('Section', '')).strip() if pd.notna(row.get('Section')) else None
                allotment = str(row.get('Allotment', '')).strip() if pd.notna(row.get('Allotment')) else None
                officer_email = str(row.get('Officer Email', '')).strip() if pd.notna(row.get('Officer Email')) else None
                registration_expiry_date = row.get('Registration Expiry Date') if pd.notna(row.get('Registration Expiry Date')) else None
                
                try:
                    cost_price = Decimal(str(price)) if pd.notna(price) else Decimal('1000')
                except (ValueError, TypeError):
                    cost_price = Decimal('1000')
                
                if pd.notna(purchase_date):
                    if isinstance(purchase_date, str):
                        try:
                            purchase_date = datetime.strptime(purchase_date, '%Y-%m-%d').date()
                        except ValueError:
                            purchase_date = None
                    elif isinstance(purchase_date, pd.Timestamp):
                        purchase_date = purchase_date.date()
                else:
                    purchase_date = None
                
                if pd.notna(registration_expiry_date):
                    if isinstance(registration_expiry_date, str):
                        try:
                            registration_expiry_date = datetime.strptime(registration_expiry_date, '%Y-%m-%d').date()
                        except ValueError:
                            registration_expiry_date = None
                    elif isinstance(registration_expiry_date, pd.Timestamp):
                        registration_expiry_date = registration_expiry_date.date()
                else:
                    registration_expiry_date = None
                
                if not name:
                    raise ValidationError(f"Row {index + 2}: Name is required")
                
                category, _ = Category.objects.get_or_create(
                    user=user,
                    name=category_name,
                    defaults={'asset_type': category_name if category_name in [c[0] for c in Category.ASSET_TYPE_CHOICES] else 'OTHER'}
                )
                
                program = None
                if program_name:
                    program, _ = Program.objects.get_or_create(
                        user=user,
                        name=program_name
                    )
                
                office = None
                if office_name:
                    office, _ = Office.objects.get_or_create(
                        user=user,
                        name=office_name
                    )
                
                supplier = None
                if supplier_name:
                    supplier, _ = Supplier.objects.get_or_create(
                        user=user,
                        name=supplier_name
                    )
                
                location = None
                if description and category.is_vehicle_related:
                    location_name = description.split('(')[0].strip()
                    if location_name:
                        location, _ = Location.objects.get_or_create(
                            user=user,
                            name=location_name
                        )
                
                officer = None
                if officer_email:
                    try:
                        officer = User.objects.get(email=officer_email)
                    except User.DoesNotExist:
                        errors.append(f"Row {index + 2}: Officer with email {officer_email} not found")
                
                vehicle_registration = None
                if category.is_vehicle_related:
                    vehicle_registration = extract_vehicle_registration(description)
                
                item = InventoryItem(
                    name=name,
                    description=description,
                    category=category,
                    program=program,
                    office=office,
                    supplier=supplier,
                    location=location,
                    unit=unit,
                    quantity=int(quantity) if pd.notna(quantity) else 1,
                    cost_price=cost_price,
                    selling_price=cost_price,
                    purchase_date=purchase_date,
                    user=user,
                    vehicle_registration=vehicle_registration,
                    registration_expiry_date=registration_expiry_date,
                    section=section,
                    allotment=allotment,
                    is_wip='WIP' in description.upper() or 'Work in Progress' in description,
                    officer=officer
                )
                
                item.full_clean()
                
                item.save()
                
                success_count += 1
                
                InventoryHistory.objects.create(
                    item=item,
                    action='NEW',
                    quantity_before=0,
                    quantity_after=item.quantity,
                    note=f"Imported from Excel row {index + 2}",
                    user=user
                )
                
            except ValidationError as e:
                error_messages = []
                if isinstance(e.message_dict, dict):
                    for field, messages in e.message_dict.items():
                        error_messages.extend([f"{field}: {msg}" for msg in messages])
                else:
                    error_messages = [str(e)]
                errors.append(f"Row {index + 2}: {', '.join(error_messages)}")
            except Exception as e:
                errors.append(f"Row {index + 2}: Unexpected error: {str(e)}")
    
    return {
        'success_count': success_count,
        'errors': errors
    }