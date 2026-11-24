import os
from django import forms
from django.conf import settings
from .models import Document, Message


class DocumentUploadForm(forms.ModelForm):
    """Form for uploading documents with file validation."""

    class Meta:
        model = Document
        fields = ['file']
        widgets = {
            'file': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,.jpg,.jpeg,.png',
            }),
        }

    def clean_file(self):
        uploaded_file = self.cleaned_data.get('file')
        if uploaded_file:
            # Validate file size
            max_size = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
            if uploaded_file.size > max_size:
                raise forms.ValidationError(
                    f'File size must be under {settings.MAX_UPLOAD_SIZE_MB} MB.'
                )

            # Validate extension
            ext = os.path.splitext(uploaded_file.name)[1].lower()
            allowed = ['.pdf', '.jpg', '.jpeg', '.png']
            if ext not in allowed:
                raise forms.ValidationError(
                    f'Only {", ".join(allowed)} files are allowed.'
                )
        return uploaded_file


class MessageForm(forms.ModelForm):
    """Form for users to send messages to the administrator."""

    class Meta:
        model = Message
        fields = ['subject', 'body']
        widgets = {
            'subject': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Subject',
            }),
            'body': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 5,
                'placeholder': 'Your message...',
            }),
        }


class AdminReplyForm(forms.Form):
    """Form for administrators to reply to user messages."""

    reply = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'placeholder': 'Type your reply...',
        }),
    )


class DocumentStatusForm(forms.Form):
    """Form for administrators to update document status."""

    status = forms.ChoiceField(
        choices=Document.STATUS_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

