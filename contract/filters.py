import django_filters
from django import forms
from .models import CoffeeContract, Country, CoffeeVariety, CoffeeGrade, ShipmentMode

class ContractFilter(django_filters.FilterSet):
    cic_contract_number = django_filters.CharFilter(
        field_name='cic_contract_number',
        lookup_expr='icontains',
        label='CIC Contract Number'
    )
    overseas_contract_number = django_filters.CharFilter(
        field_name='overseas_contract_number',
        lookup_expr='icontains',
        label='Overseas Contract Number'
    )
    date_of_contract = django_filters.DateFilter(
        widget=forms.DateInput(attrs={'type': 'date'})
    )
    date_of_contract_range = django_filters.DateFromToRangeFilter(
        field_name='date_of_contract',
        widget=django_filters.widgets.RangeWidget(attrs={'type': 'date'})
    )
    contract_type = django_filters.ChoiceFilter(
        choices=CoffeeContract.ContractType.choices
    )
    status = django_filters.ChoiceFilter(
        choices=CoffeeContract.ContractStatus.choices,
        label='Contract Status'
    )
    member_country = django_filters.ModelChoiceFilter(
        queryset=Country.objects.all()
    )
    coffee_grade = django_filters.ModelChoiceFilter(
        queryset=CoffeeGrade.objects.all()
    )
    coffee_variety = django_filters.ModelChoiceFilter(
        queryset=CoffeeVariety.objects.all()
    )
    quantity_in_bags = django_filters.RangeFilter()
    fob_price_pgk = django_filters.RangeFilter(
        label='FOB Price (PGK) Range'
    )
    buyer = django_filters.CharFilter(
        field_name='buyer',
        lookup_expr='icontains',
        label='Buyer Name'
    )
    buyer_location = django_filters.CharFilter(
        field_name='buyer_location',
        lookup_expr='icontains',
        label='Buyer Location'
    )
    port_of_destination = django_filters.CharFilter(
        field_name='port_of_destination',
        lookup_expr='icontains'
    )
    month_of_export = django_filters.DateFilter(
        field_name='month_of_export',
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='Month of Export'
    )
    farmer = django_filters.CharFilter(
        field_name='farmer',
        lookup_expr='icontains',
        label='Farmer Name'
    )
    packaging_mode = django_filters.ChoiceFilter(
        choices=CoffeeContract.PackagingMode.choices
    )
    shipment_mode = django_filters.ModelChoiceFilter(
        queryset=ShipmentMode.objects.all()
    )
    estimated_shipment_date = django_filters.DateFilter(
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='Estimated Shipment Date'
    )
    estimated_shipment_date_range = django_filters.DateFromToRangeFilter(
        field_name='estimated_shipment_date',
        widget=django_filters.widgets.RangeWidget(attrs={'type': 'date'}),
        label='Estimated Shipment Date Range'
    )
    actual_shipment_date = django_filters.DateFilter(
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='Actual Shipment Date'
    )
    actual_shipment_date_range = django_filters.DateFromToRangeFilter(
        field_name='actual_shipment_date',
        widget=django_filters.widgets.RangeWidget(attrs={'type': 'date'}),
        label='Actual Shipment Date Range'
    )
    processing_method = django_filters.ChoiceFilter(
        choices=CoffeeContract.ProcessingMethods.choices
    )
    certificate_number = django_filters.CharFilter(
        lookup_expr='icontains',
        label='Certificate Number'
    )

    class Meta:
        model = CoffeeContract
        fields = [
            'cic_contract_number', 'overseas_contract_number', 'date_of_contract',
            'contract_type', 'status', 'member_country', 'coffee_grade',
            'coffee_variety', 'quantity_in_bags', 'fob_price_pgk', 'buyer',
            'buyer_location', 'port_of_destination', 'month_of_export', 'farmer',
            'packaging_mode', 'shipment_mode', 'estimated_shipment_date',
            'actual_shipment_date', 'processing_method', 'certificate_number'
        ]
        order_by = [
            ('-date_of_contract', 'Newest First'),
            ('date_of_contract', 'Oldest First'),
            ('-fob_price_pgk', 'Highest Price First'),
            ('fob_price_pgk', 'Lowest Price First'),
            ('exporter__exporter_name', 'Exporter (A-Z)'),
            ('-exporter__exporter_name', 'Exporter (Z-A)'),
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Set default ordering
        self.filters['o'] = django_filters.OrderingFilter(
            choices=self.Meta.order_by,
            initial='-date_of_contract'
        )