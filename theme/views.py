from django.shortcuts import render


def test_tailwind(request):
    return render(request, 'theme/test_tailwind.html')
