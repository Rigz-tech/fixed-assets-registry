import logging

from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Q
from django.http import JsonResponse

from .forms import FORM_CONFIG
from .models import CustomUser

logger = logging.getLogger(__name__)

def handle_form_submission(request, FORM_CONFIG):
    """Handle form submission logic (POST requests)"""
    form_type = request.POST.get('form_type', 'user')
    config = FORM_CONFIG.get(form_type)

    if not config:
        return JsonResponse({
            'success': False,
            'message': 'Invalid form type',
            'errors': {'form_type': ['Invalid form type submitted']}
        }, status=400)

    # Permission check for exporter form
    if form_type == 'exporter' and request.user.user_type not in [CustomUser.UserType.ADMIN, CustomUser.UserType.HOD]:
        return JsonResponse({
            'success': False,
            'message': 'Permission denied',
            'errors': {'__all__': ['Only Admin and HOD users can create exporters']}
        }, status=403)

    try:
        FormClass = config['class']
        form_kwargs = {
            'data': request.POST,
            'files': request.FILES if config['file_upload'] else None
        }
        if hasattr(FormClass, 'request'):
            form_kwargs['request'] = request
            
        form = FormClass(**form_kwargs)

        if not form.is_valid():
            return JsonResponse({
                'success': False,
                'message': 'Please correct the errors below',
                'errors': form.errors.get_json_data(),
            }, status=400)

        instance = form.save()
        response_data = {
            'success': True,
            'message': f'{config["title"]} saved successfully!',
            'data': {
                'id': instance.id,
                'name': str(instance)
            }
        }

        if request.headers.get('HX-Request'):
            form = get_form_instance(form_type, request=request)
            return {
                'template': config['template'],
                'context': {
                    'form': form,
                    'form_title': config.get('title', 'Form'),
                    'form_icon': config.get('icon', 'edit'),
                    'form_type': form_type,
                    'success_message': response_data['message']
                }
            }

        return JsonResponse(response_data)

    except ValidationError as e:
        logger.error(f"Validation error saving {form_type}: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': 'Validation error',
            'errors': e.message_dict if hasattr(e, 'message_dict') else {'__all__': [str(e)]},
        }, status=400)

    except Exception as e:
        logger.error(f"Error saving {form_type} form: {str(e)}", exc_info=True)
        return JsonResponse({
            'success': False,
            'message': f'Error saving {config["title"]}',
            'error': str(e)
        }, status=500)

def get_form_context(request, FORM_CONFIG, form_type=None, include_user_list=True):
    """Generate context for form display (GET requests)"""
    form_type = form_type or request.GET.get('form_type', 'user')
    config = FORM_CONFIG.get(form_type)
    form = get_form_instance(form_type, request=request) if config else None
    
    context = {
        'form': form,
        'form_title': config.get('title', 'Form') if config else '',
        'form_icon': config.get('icon', 'edit') if config else '',
        'form_type': form_type,
    }
    
    if include_user_list:
        user_list_context = get_user_list_context(request)
        context.update(user_list_context)
    
    return context

def get_user_list_context(request):
    """Handle user list filtering and pagination"""
    # Get filter parameters from request
    search_query = request.GET.get('q', '').strip()
    filter_id = request.GET.get('id', '').strip()
    user_type = request.GET.get('user_type', '').strip()
    page_number = request.GET.get('page', 1)
    
    # Start with base queryset
    users = CustomUser.objects.all().order_by('username')
    
    # Apply filters
    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(phone_number__icontains=search_query)
        )
    
    if filter_id:
        try:
            users = users.filter(id=int(filter_id))
        except ValueError:
            pass  # Ignore invalid ID inputs
    
    if user_type:
        users = users.filter(user_type=user_type)
    
    # Pagination
    paginator = Paginator(users, 10)  # Show 10 users per page
    
    try:
        page_obj = paginator.page(page_number)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)
    
    return {
        'users': page_obj,
        'page_obj': page_obj,
        'search_query': search_query,
        'filter_id': filter_id,
        'user_type': user_type,
    }

def get_form_instance(form_type, request=None):
    """Get initialized form instance based on form type"""
    config = FORM_CONFIG.get(form_type)
    if not config:
        return None
        
    form_kwargs = {}
    if hasattr(config['class'], 'request'):
        form_kwargs['request'] = request
        
    return config['class'](**form_kwargs)