# pharmacy/validators.py
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from phonenumbers import parse, is_valid_number, NumberParseException

def validate_pg_phone(value):
    try:
        num = parse(value, "PG")  # Specify Papua New Guinea country code
        if not is_valid_number(num):
            raise ValidationError(_("The phone number entered is not valid for Papua New Guinea."))
        return value
    except NumberParseException:
        raise ValidationError(_("Invalid phone number format."))

def validate_max_size(value):
    max_size = 5 * 1024 * 1024  # 5MB
    if value.size > max_size:
        raise ValidationError(_("File size cannot exceed 5 MB"))


def validate_file_size(value, max_size):
    if value.size > max_size:
        raise ValidationError(_("File size cannot exceed %s MB" % (max_size / (1024 * 1024))))

class MaxFileSizeValidator:
    def __init__(self, max_size):
        self.max_size = max_size

    def __call__(self, value):
        if value.size > self.max_size:
            raise ValidationError(_("File size cannot exceed %s MB" % (self.max_size / (1024 * 1024))))
