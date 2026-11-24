from django.contrib import admin
from .models import Document, Message


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ['original_filename', 'user', 'status', 'uploaded_at']
    list_filter = ['status', 'uploaded_at']
    search_fields = ['original_filename', 'user__username']


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ['subject', 'user', 'created_at', 'has_reply']
    list_filter = ['created_at']
    search_fields = ['subject', 'user__username']

