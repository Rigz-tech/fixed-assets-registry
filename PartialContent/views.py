from django.contrib.auth.decorators import login_required
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from contract.models import CustomUser


# fetch custom user list form the contract app
def fetch_customuser_list(request):
    search_query = request.GET.get("q", "").strip()
    filter_id = request.GET.get("id", "").strip()
    page = request.GET.get("page", 1)
    
    users = CustomUser.objects.all()
    
    # Filter users by name or ID
    if search_query:
        users = users.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(username__icontains=search_query)
        )
    
    if filter_id:
        try:
            users = users.filter(id=int(filter_id))
        except ValueError:
            users = CustomUser.objects.none()
    
    users = users.order_by('-date_joined')  # Optional: Order latest first
    
    # Pagination
    paginator = Paginator(users, 10)  # Show 10 users per page
    try:
        users_page = paginator.page(page)
    except PageNotAnInteger:
        users_page = paginator.page(1)
    except EmptyPage:
        users_page = paginator.page(paginator.num_pages)
    
    context = {
        "users": users_page,
        "search_query": search_query,
        "filter_id": filter_id,
        "paginator": paginator,
        "page_obj": users_page,
        "is_paginated": users_page.has_other_pages()
    }
    
    return render(request, 'PartialContent/customuser_list_src.html', context)


@require_http_methods(["GET"])
@login_required
def customuser_list_filter(request):
    search_query = request.GET.get("q", "").strip()
    filter_id = request.GET.get("id", "").strip()
    page = request.GET.get("page", 1)

    # Filter users by name or ID
    users = CustomUser.objects.filter(is_active=True)

    if search_query:
        users = users.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(username__icontains=search_query)
        )

    if filter_id:
        try:
            users = users.filter(id=int(filter_id))
        except ValueError:
            users = CustomUser.objects.none()

    users = users.order_by('-date_joined')  # Optional: Order latest first

    # Pagination
    paginator = Paginator(users, 10)  # Show 10 users per page
    try:
        users_page = paginator.page(page)
    except PageNotAnInteger:
        users_page = paginator.page(1)
    except EmptyPage:
        users_page = paginator.page(paginator.num_pages)

    context = {
        "users": users_page,
        "search_query": search_query,
        "filter_id": filter_id,
        "paginator": paginator,
        "page_obj": users_page,
        "is_paginated": users_page.has_other_pages()
    }

    return render(request, "PartialContent/customuser_list_filter.html", context)
