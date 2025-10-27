from rest_framework import serializers
from .models import CoffeeContract, QcVerifiedContract

class CoffeeExportSerializer(serializers.ModelSerializer):
    # Computed fields (read-only)
    total_weight = serializers.DecimalField(source='total_weight', max_digits=14, decimal_places=2, read_only=True)
    total_cup_points = serializers.IntegerField(source='total_cup_points', read_only=True)
    total_contract_value_pgk = serializers.DecimalField(source='total_contract_value_pgk', max_digits=18, decimal_places=2, read_only=True)
    days_until_shipment = serializers.IntegerField(source='days_until_shipment', read_only=True)
    is_active = serializers.BooleanField(source='is_active', read_only=True)
    is_approved = serializers.BooleanField(source='is_approved', read_only=True)
    can_be_edited = serializers.BooleanField(source='can_be_edited', read_only=True)
    is_specialty_coffee = serializers.BooleanField(source='is_specialty_coffee', read_only=True)
    is_recent_contract = serializers.BooleanField(source='is_recent_contract', read_only=True)
    month_year_export = serializers.CharField(source='month_year_export', read_only=True)

    # ForeignKey fields (use PrimaryKeyRelatedField or SlugRelatedField as needed)
    exporter = serializers.PrimaryKeyRelatedField(queryset=CoffeeContract._meta.get_field('exporter').related_model.objects.all())
    member_country = serializers.PrimaryKeyRelatedField(queryset=CoffeeContract._meta.get_field('member_country').related_model.objects.all())
    country_of_destination = serializers.PrimaryKeyRelatedField(queryset=CoffeeContract._meta.get_field('country_of_destination').related_model.objects.all())
    coffee_grade = serializers.PrimaryKeyRelatedField(queryset=CoffeeContract._meta.get_field('coffee_grade').related_model.objects.all())
    coffee_variety = serializers.PrimaryKeyRelatedField(
        queryset=CoffeeContract._meta.get_field('coffee_variety').related_model.objects.all(),
        required=False, allow_null=True
    )
    shipment_mode = serializers.PrimaryKeyRelatedField(queryset=CoffeeContract._meta.get_field('shipment_mode').related_model.objects.all())

    class Meta:
        model = CoffeeContract
        fields = '__all__'
        read_only_fields = (
            'contract_id', 'series_counter', 'fob_price_pgk', 'qr_code',
            'year', 'month',
            'total_weight', 'total_cup_points', 'total_contract_value_pgk',
            'days_until_shipment', 'is_active', 'is_approved', 'can_be_edited',
            'is_specialty_coffee', 'is_recent_contract', 'month_year_export',
        )

    def validate(self, data):
        contract_type = data.get('contract_type') or getattr(self.instance, 'contract_type', None)
        if contract_type == CoffeeContract.ContractType.PROFORMA_A2:
            missing = []
            for field in ['farmer', 'province', 'certificate_number']:
                value = data.get(field)
                # If updating, check instance if not in data
                if value is None and self.instance:
                    value = getattr(self.instance, field, None)
                if not value:
                    missing.append(field.replace('_', ' ').title())
            if missing:
                raise serializers.ValidationError(
                    f"{', '.join(missing)} {'are' if len(missing) > 1 else 'is'} required for Proforma A2."
                )
        return data


class QcVerifiedCoffeeExportSerializer(serializers.ModelSerializer):
    class Meta:
        model = QcVerifiedContract
        fields = '__all__'
        read_only_fields = ('contract_id', 'series_counter', 'fob_price_pgk')

    def validate(self, data):
        if data.get('proforma_type') == 'A2':
            if not all([data.get('farmer'), data.get('province'), data.get('certificate_number')]):
                raise serializers.ValidationError("Farmer, Province, and Certificate Number are required for Proforma A2.")
        return data   