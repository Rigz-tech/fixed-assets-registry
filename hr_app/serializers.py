# serializers.py
from rest_framework import serializers
from .models import CoffeeGrowerProfile, Jobs

class CoffeeGrowerSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoffeeGrowerProfile
        fields = '__all__'


class JobsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Jobs
        fields = '__all__'
