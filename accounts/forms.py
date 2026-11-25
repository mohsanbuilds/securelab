from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.utils.safestring import mark_safe
from django.urls import reverse


class RegistrationForm(UserCreationForm):
    """Registration form requiring a unique email address."""

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'name@example.com',
            'autocomplete': 'email',
        }),
    )

    class Meta:
        model = User
        fields = ['username', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ['username', 'password1', 'password2']:
            if field_name in self.fields:
                self.fields[field_name].widget.attrs.update({
                    'class': 'form-control',
                })
        self.fields['username'].widget.attrs['placeholder'] = 'Choose a username'
        if 'password1' in self.fields:
            self.fields['password1'].widget.attrs['placeholder'] = 'Create a secure password'
        if 'password2' in self.fields:
            self.fields['password2'].widget.attrs['placeholder'] = 'Confirm your password'

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('A user with this email address already exists.')
        return email


class LoginForm(AuthenticationForm):
    """
    Authentication form that detects unverified accounts and provides
    a direct link to resend the verification email.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter your username',
            'autocomplete': 'username',
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        })

    def clean(self):
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username and password:
            self.user_cache = authenticate(
                self.request,
                username=username,
                password=password,
            )
            if self.user_cache is None:
                # Check whether the credentials are correct but the account is inactive
                try:
                    user = User.objects.get_by_natural_key(username)
                    if user.check_password(password) and not user.is_active:
                        resend_url = reverse('accounts:resend_verification')
                        raise ValidationError(
                            mark_safe(
                                'Your account has not been activated yet. Please check your email inbox to verify your account, '
                                f'or <a href="{resend_url}" class="alert-link">click here to resend the verification link</a>.'
                            ),
                            code='inactive',
                        )
                except User.DoesNotExist:
                    pass

                raise self.get_invalid_login_error()
            else:
                self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class ResendVerificationForm(forms.Form):
    """Form to request a new verification email."""

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'name@example.com',
            'autocomplete': 'email',
        }),
    )

    def clean_email(self):
        return self.cleaned_data.get('email', '').strip().lower()


class AdminLoginForm(AuthenticationForm):
    """
    Authentication form for the administrator-only login portal.

    Rejects non-staff accounts cleanly during form validation so ordinary
    users cannot establish an admin session through this portal.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Administrator username',
            'autocomplete': 'username',
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Administrator password',
            'autocomplete': 'current-password',
        })

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError(
                'Access denied. This portal is restricted to administrator accounts only. '
                'Your account does not have administrator privileges.',
                code='not_staff',
            )
