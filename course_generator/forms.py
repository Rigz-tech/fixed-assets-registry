from django import forms

from .models import Course, CourseModule


class CourseGeneratorForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = [
            'title',
            'description',
            'subject',
            'level',
            'duration_hours',
            'target_audience',
            'learning_objectives',
            'prerequisites'
        ]
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter course title'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Describe your course in detail'
            }),
            'subject': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Mathematics, Programming, History'
            }),
            'level': forms.Select(attrs={
                'class': 'form-select'
            }),
            'duration_hours': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1
            }),
            'target_audience': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Who is this course designed for?'
            }),
            'learning_objectives': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'What will students learn? (one objective per line)'
            }),
            'prerequisites': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Any prior knowledge required? (optional)'
            }),
        }

class CourseModuleForm(forms.ModelForm):
    class Meta:
        model = CourseModule
        fields = [
            'title',
            'description',
            'order',
            'duration_minutes',
            'learning_objectives',
            'key_concepts'
        ]
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Module title'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3
            }),
            'order': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1
            }),
            'duration_minutes': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1
            }),
            'learning_objectives': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3
            }),
            'key_concepts': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3
            }),
        }
