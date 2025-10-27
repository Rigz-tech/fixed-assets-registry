import csv
import json
import os
import textwrap
import uuid
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

from .forms import CourseGeneratorForm
from .models import Course, CourseModule, GeneratedContent


@login_required
def course_generator(request):
    if request.method == 'POST':
        form = CourseGeneratorForm(request.POST)
        if form.is_valid():
            course = form.save(commit=False)
            course.created_by = request.user
            course.save()

            # Generate course modules automatically
            generate_course_modules(course)

            # Generate course materials in different formats
            generate_course_materials(course)

            messages.success(request, 'Course generated successfully! Materials are ready for download.')
            return redirect('course_detail', course_id=course.id)
    else:
        form = CourseGeneratorForm()

    return render(request, 'course_generator/generator.html', {'form': form})

@login_required
def course_detail(request, course_id):
    course = get_object_or_404(Course, id=course_id, created_by=request.user)
    modules = course.modules.all()
    generated_content = course.generated_content.all()

    return render(request, 'course_generator/course_detail.html', {
        'course': course,
        'modules': modules,
        'generated_content': generated_content
    })

@login_required
def course_list(request):
    courses = Course.objects.filter(created_by=request.user).order_by('-created_at')
    paginator = Paginator(courses, 12)  # Show 12 courses per page
    page_number = request.GET.get('page')
    courses = paginator.get_page(page_number)

    return render(request, 'course_generator/course_list.html', {'courses': courses})

@login_required
def download_content(request, content_id):
    content = get_object_or_404(GeneratedContent, id=content_id, course__created_by=request.user)
    content.download_count += 1
    content.save()

    file_path = content.file_path
    if os.path.exists(file_path):
        with open(file_path, 'rb') as fh:
            response = HttpResponse(fh.read(), content_type='application/octet-stream')
            response['Content-Disposition'] = f'attachment; filename="{content.course.title}_{content.content_type}.{content.content_type}"'
            return response
    else:
        messages.error(request, 'File not found.')
        return redirect('course_detail', course_id=content.course.id)

def generate_course_modules(course):
    """Generate course modules based on course details"""
    objectives = course.learning_objectives.split('\n')
    duration_per_module = max(30, course.duration_hours * 60 // max(len(objectives), 1))

    for i, objective in enumerate(objectives, 1):
        if objective.strip():
            CourseModule.objects.create(
                course=course,
                title=f"Module {i}: {objective.strip()[:50]}",
                description=f"Detailed exploration of {objective.strip().lower()}",
                order=i,
                duration_minutes=duration_per_module,
                learning_objectives=objective.strip(),
                key_concepts=f"Key concepts for {objective.strip().lower()}"
            )

def generate_course_materials(course):
    """Generate course materials in different formats"""
    # Create media directory for course materials
    course_dir = os.path.join(settings.MEDIA_ROOT, 'course_materials', str(course.id))
    os.makedirs(course_dir, exist_ok=True)

    # Generate PDF
    pdf_path = generate_pdf(course, course_dir)
    GeneratedContent.objects.create(
        course=course,
        content_type='pdf',
        file_path=pdf_path,
        file_size=os.path.getsize(pdf_path)
    )

    # Generate HTML
    html_path = generate_html(course, course_dir)
    GeneratedContent.objects.create(
        course=course,
        content_type='html',
        file_path=html_path,
        file_size=os.path.getsize(html_path)
    )

    # Generate Text
    txt_path = generate_text(course, course_dir)
    GeneratedContent.objects.create(
        course=course,
        content_type='txt',
        file_path=txt_path,
        file_size=os.path.getsize(txt_path)
    )

    # Generate JSON
    json_path = generate_json(course, course_dir)
    GeneratedContent.objects.create(
        course=course,
        content_type='json',
        file_path=json_path,
        file_size=os.path.getsize(json_path)
    )

    # Generate CSV
    csv_path = generate_csv(course, course_dir)
    GeneratedContent.objects.create(
        course=course,
        content_type='csv',
        file_path=csv_path,
        file_size=os.path.getsize(csv_path)
    )

    # Generate JPG (course overview image)
    jpg_path = generate_jpg(course, course_dir)
    GeneratedContent.objects.create(
        course=course,
        content_type='jpg',
        file_path=jpg_path,
        file_size=os.path.getsize(jpg_path)
    )

def generate_pdf(course, course_dir):
    """Generate PDF course material"""
    filename = f"{course.title.replace(' ', '_')}_course.pdf"
    filepath = os.path.join(course_dir, filename)

    doc = SimpleDocTemplate(filepath, pagesize=A4)
    styles = getSampleStyleSheet()
    story = []

    # Title
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        alignment=1  # Center alignment
    )
    story.append(Paragraph(course.title, title_style))
    story.append(Spacer(1, 12))

    # Course details
    story.append(Paragraph(f"<b>Subject:</b> {course.subject}", styles['Normal']))
    story.append(Paragraph(f"<b>Level:</b> {course.level.title()}", styles['Normal']))
    story.append(Paragraph(f"<b>Duration:</b> {course.duration_hours} hours", styles['Normal']))
    story.append(Paragraph(f"<b>Target Audience:</b> {course.target_audience}", styles['Normal']))
    story.append(Spacer(1, 20))

    # Description
    story.append(Paragraph("<b>Course Description:</b>", styles['Heading2']))
    story.append(Paragraph(course.description, styles['Normal']))
    story.append(Spacer(1, 20))

    # Learning Objectives
    story.append(Paragraph("<b>Learning Objectives:</b>", styles['Heading2']))
    for objective in course.learning_objectives.split('\n'):
        if objective.strip():
            story.append(Paragraph(f"• {objective.strip()}", styles['Normal']))
    story.append(Spacer(1, 20))

    # Modules
    story.append(Paragraph("<b>Course Modules:</b>", styles['Heading2']))
    for module in course.modules.all():
        story.append(Paragraph(f"<b>{module.title}</b>", styles['Heading3']))
        story.append(Paragraph(module.description, styles['Normal']))
        story.append(Paragraph(f"Duration: {module.duration_minutes} minutes", styles['Normal']))
        story.append(Spacer(1, 10))

    doc.build(story)
    return filepath

def generate_html(course, course_dir):
    """Generate HTML course material"""
    filename = f"{course.title.replace(' ', '_')}_course.html"
    filepath = os.path.join(course_dir, filename)

    context = {
        'course': course,
        'modules': course.modules.all()
    }

    html_content = render_to_string('course_generator/course_template.html', context)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html_content)

    return filepath

def generate_text(course, course_dir):
    """Generate plain text course material"""
    filename = f"{course.title.replace(' ', '_')}_course.txt"
    filepath = os.path.join(course_dir, filename)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(f"COURSE: {course.title}\n")
        f.write("=" * 50 + "\n\n")
        f.write(f"Subject: {course.subject}\n")
        f.write(f"Level: {course.level.title()}\n")
        f.write(f"Duration: {course.duration_hours} hours\n")
        f.write(f"Target Audience: {course.target_audience}\n\n")
        f.write("DESCRIPTION:\n")
        f.write("-" * 20 + "\n")
        f.write(f"{course.description}\n\n")
        f.write("LEARNING OBJECTIVES:\n")
        f.write("-" * 25 + "\n")
        for objective in course.learning_objectives.split('\n'):
            if objective.strip():
                f.write(f"• {objective.strip()}\n")
        f.write("\nCOURSE MODULES:\n")
        f.write("-" * 18 + "\n")
        for module in course.modules.all():
            f.write(f"\n{module.title}\n")
            f.write(f"Duration: {module.duration_minutes} minutes\n")
            f.write(f"{module.description}\n")

    return filepath

def generate_json(course, course_dir):
    """Generate JSON course material"""
    filename = f"{course.title.replace(' ', '_')}_course.json"
    filepath = os.path.join(course_dir, filename)

    course_data = {
        'id': str(course.id),
        'title': course.title,
        'description': course.description,
        'subject': course.subject,
        'level': course.level,
        'duration_hours': course.duration_hours,
        'target_audience': course.target_audience,
        'learning_objectives': course.learning_objectives.split('\n'),
        'prerequisites': course.prerequisites,
        'created_at': course.created_at.isoformat(),
        'modules': []
    }

    for module in course.modules.all():
        module_data = {
            'id': str(module.id),
            'title': module.title,
            'description': module.description,
            'order': module.order,
            'duration_minutes': module.duration_minutes,
            'learning_objectives': module.learning_objectives,
            'key_concepts': module.key_concepts
        }
        course_data['modules'].append(module_data)

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(course_data, f, indent=2, ensure_ascii=False)

    return filepath

def generate_csv(course, course_dir):
    """Generate CSV course material"""
    filename = f"{course.title.replace(' ', '_')}_course.csv"
    filepath = os.path.join(course_dir, filename)

    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)

        # Course information
        writer.writerow(['Course Information'])
        writer.writerow(['Title', course.title])
        writer.writerow(['Subject', course.subject])
        writer.writerow(['Level', course.level])
        writer.writerow(['Duration (hours)', course.duration_hours])
        writer.writerow(['Target Audience', course.target_audience])
        writer.writerow(['Description', course.description])
        writer.writerow(['Prerequisites', course.prerequisites])
        writer.writerow([])

        # Learning objectives
        writer.writerow(['Learning Objectives'])
        for objective in course.learning_objectives.split('\n'):
            if objective.strip():
                writer.writerow([objective.strip()])
        writer.writerow([])

        # Modules
        writer.writerow(['Course Modules'])
        writer.writerow(['Module Title', 'Duration (minutes)', 'Description', 'Learning Objectives', 'Key Concepts'])
        for module in course.modules.all():
            writer.writerow([
                module.title,
                module.duration_minutes,
                module.description,
                module.learning_objectives,
                module.key_concepts
            ])

    return filepath

def generate_jpg(course, course_dir):
    """Generate JPG course overview image"""
    filename = f"{course.title.replace(' ', '_')}_overview.jpg"
    filepath = os.path.join(course_dir, filename)

    # Create image
    img = Image.new('RGB', (800, 600), color='white')
    draw = ImageDraw.Draw(img)

    try:
        # Try to use a default font
        font_large = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 24)
        font_medium = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 16)
        font_small = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 12)
    except:
        # Fallback to default font
        font_large = ImageFont.load_default()
        font_medium = ImageFont.load_default()
        font_small = ImageFont.load_default()

    # Title
    title_wrapped = textwrap.wrap(course.title, width=30)
    y_position = 50
    for line in title_wrapped:
        draw.text((50, y_position), line, fill='black', font=font_large)
        y_position += 30

    y_position += 20

    # Course details
    details = [
        f"Subject: {course.subject}",
        f"Level: {course.level.title()}",
        f"Duration: {course.duration_hours} hours",
        f"Modules: {course.modules.count()}"
    ]

    for detail in details:
        draw.text((50, y_position), detail, fill='black', font=font_medium)
        y_position += 25

    y_position += 30

    # Description
    draw.text((50, y_position), "Description:", fill='black', font=font_medium)
    y_position += 25
    desc_wrapped = textwrap.wrap(course.description, width=60)
    for line in desc_wrapped:
        draw.text((50, y_position), line, fill='black', font=font_small)
        y_position += 18

    img.save(filepath, 'JPEG', quality=85)
    return filepath
