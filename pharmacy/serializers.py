# pharmacy/serializers.py
from django.core.exceptions import ValidationError
from rest_framework import serializers

from .models import Dispensation, Drug, PrescriptionItem


class DispensationSerializer(serializers.ModelSerializer):
    batch_info = serializers.SerializerMethodField()
    dispensed_by_name = serializers.CharField(source='dispensed_by.user.get_full_name', read_only=True)

    class Meta:
        model = Dispensation
        fields = ['id', 'batch', 'batch_info', 'quantity', 'dispensed_by', 
                'dispensed_by_name', 'dispensation_date', 'notes']
        read_only_fields = ['dispensed_by', 'dispensation_date']

    def get_batch_info(self, obj):
        return {
            'number': obj.batch.batch_number,
            'expiry': obj.batch.expiration_date
        }

class PrescriptionItemSerializer(serializers.ModelSerializer):
    drug_name = serializers.CharField(source='drug.name', read_only=True)
    drug_brand = serializers.CharField(source='drug.brand_name', read_only=True)
    remaining_quantity = serializers.IntegerField(read_only=True)
    dispensations = DispensationSerializer(many=True, read_only=True)
    can_dispense = serializers.SerializerMethodField()

    class Meta:
        model = PrescriptionItem
        fields = [
            'id', 'prescription', 'drug', 'drug_name', 'drug_brand',
            'dosage', 'custom_dosage', 'frequency', 'duration_days',
            'quantity', 'remaining_quantity', 'is_dispensed',
            'instructions', 'dispensations', 'can_dispense'
        ]
        read_only_fields = ['is_dispensed', 'remaining_quantity']
        extra_kwargs = {
            'prescription': {'write_only': True}
        }

    def get_can_dispense(self, obj):
        request = self.context.get('request')
        return (
            request and
            hasattr(request.user, 'pharmacy_staff_profile') and
            request.user.pharmacy_staff_profile.staff_type == 'PHARMACIST' and
            not obj.is_dispensed
        )

    def validate(self, data):
        if data.get('dosage') == 'custom' and not data.get('custom_dosage'):
            raise serializers.ValidationError(
                "Custom dosage required when dosage type is 'custom'"
            )
        
        if 'drug' in data and 'quantity' in data:
            if data['drug'].stock < data['quantity']:
                raise serializers.ValidationError(
                    f"Insufficient stock. Only {data['drug'].stock} available"
                )
        
        return data