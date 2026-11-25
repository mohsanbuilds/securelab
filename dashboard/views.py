from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import FileResponse, Http404
from django.utils import timezone

from .models import Document, Message
from .forms import (
    DocumentUploadForm,
    MessageForm,
    AdminReplyForm,
    DocumentStatusForm,
)


def is_admin(user):
    """Check if user is an authenticated staff member / administrator."""
    return user.is_authenticated and user.is_staff


# ──────────────────────────────────────────────
#  User dashboard views
# ──────────────────────────────────────────────

@login_required
def home(request):
    """User dashboard — overview of documents and messages."""
    documents = Document.objects.filter(user=request.user)
    user_messages = Message.objects.filter(user=request.user)
    return render(request, 'dashboard/home.html', {
        'documents': documents,
        'user_messages': user_messages,
    })


@login_required
def upload_document(request):
    """Handle document upload."""
    if request.method == 'POST':
        form = DocumentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            doc.user = request.user
            doc.original_filename = request.FILES['file'].name
            doc.save()
            messages.success(request, 'Document uploaded successfully.')
            return redirect('dashboard:home')
    else:
        form = DocumentUploadForm()

    return render(request, 'dashboard/upload.html', {'form': form})


@login_required
def send_message(request):
    """Handle sending a message to the administrator."""
    if request.method == 'POST':
        form = MessageForm(request.POST)
        if form.is_valid():
            msg = form.save(commit=False)
            msg.user = request.user
            msg.save()
            messages.success(request, 'Message sent to administrator.')
            return redirect('dashboard:home')
    else:
        form = MessageForm()

    return render(request, 'dashboard/send_message.html', {'form': form})


@login_required
def serve_document(request, pk):
    """Serve a private document file — only the owner or staff can access."""
    doc = get_object_or_404(Document, pk=pk)
    if doc.user != request.user and not request.user.is_staff:
        raise Http404
    try:
        return FileResponse(doc.file.open('rb'), content_type='application/octet-stream')
    except FileNotFoundError:
        raise Http404


# ──────────────────────────────────────────────
#  Admin dashboard views
# ──────────────────────────────────────────────

@login_required(login_url='/accounts/admin-login/')
@user_passes_test(is_admin, login_url='/accounts/admin-login/')
def admin_dashboard(request):
    """Admin overview — users, documents, messages."""
    users = User.objects.all().order_by('-date_joined')
    documents = Document.objects.select_related('user').all()
    all_messages = Message.objects.select_related('user').all()
    return render(request, 'dashboard/admin_dashboard.html', {
        'users': users,
        'documents': documents,
        'all_messages': all_messages,
    })


@login_required(login_url='/accounts/admin-login/')
@user_passes_test(is_admin, login_url='/accounts/admin-login/')
def admin_reply(request, pk):
    """Admin replies to a user message."""
    msg = get_object_or_404(Message, pk=pk)
    if request.method == 'POST':
        form = AdminReplyForm(request.POST)
        if form.is_valid():
            msg.admin_reply = form.cleaned_data['reply']
            msg.replied_at = timezone.now()
            msg.save()
            messages.success(request, f'Reply sent to {msg.user.username}.')
            return redirect('dashboard:admin_dashboard')
    else:
        form = AdminReplyForm()

    return render(request, 'dashboard/admin_reply.html', {'msg': msg, 'form': form})


@login_required(login_url='/accounts/admin-login/')
@user_passes_test(is_admin, login_url='/accounts/admin-login/')
def update_document_status(request, pk):
    """Admin updates the status of an uploaded document."""
    doc = get_object_or_404(Document, pk=pk)
    if request.method == 'POST':
        form = DocumentStatusForm(request.POST)
        if form.is_valid():
            doc.status = form.cleaned_data['status']
            doc.save()
            messages.success(request, f'Document status updated to "{doc.get_status_display()}".')
            return redirect('dashboard:admin_dashboard')
    else:
        form = DocumentStatusForm(initial={'status': doc.status})

    return render(request, 'dashboard/update_status.html', {'doc': doc, 'form': form})

