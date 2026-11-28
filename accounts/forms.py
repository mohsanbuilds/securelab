from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm, PasswordResetForm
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


class AdminLoginForm(forms.Form):
    """
    Email-based authentication form for the administrator-only login portal.

    Authenticates only active accounts with is_staff=True. Regular users and
    inactive accounts cannot establish a session through this portal.
    """

    email = forms.EmailField(
        label='Email address',
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Administrator email address',
            'autocomplete': 'email',
        }),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control pe-5',
            'placeholder': 'Administrator password',
            'autocomplete': 'current-password',
        }),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip()

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('email')
        password = cleaned_data.get('password')

        if email and password:
            candidates = User.objects.filter(email__iexact=email).order_by(
                '-is_staff', '-is_active', 'id'
            )
            non_staff_matched = False

            for candidate in candidates:
                user = authenticate(
                    self.request,
                    username=candidate.username,
                    password=password,
                )
                if user is not None:
                    if user.is_active and user.is_staff:
                        self.user_cache = user
                        return cleaned_data
                    if user.is_active and not user.is_staff:
                        non_staff_matched = True

            if non_staff_matched:
                raise ValidationError(
                    'Access denied. This portal is restricted to active administrator '
                    'accounts only. Your account does not have administrator privileges.',
                    code='not_staff',
                )

            raise ValidationError(
                'Invalid email address or password. Please try again.',
                code='invalid_login',
            )

        return cleaned_data

    def get_user(self):
        return self.user_cache


class AdminPasswordResetForm(PasswordResetForm):
    """
    Password reset form restricted strictly to active staff administrators.

    Ordinary users and inactive accounts yield no recipients while the view
    still presents a generic confirmation screen to avoid account enumeration.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Administrator email address',
            'autocomplete': 'email',
        })

    def get_users(self, email):
        normalized_email = (email or '').strip().casefold()
        active_staff = User.objects.filter(
            email__iexact=normalized_email,
            is_active=True,
            is_staff=True,
        )
        return (
            user for user in active_staff
            if user.has_usable_password()
            and (user.email or '').strip().casefold() == normalized_email
        )
