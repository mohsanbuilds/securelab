import logging
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.models import User
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings

from .forms import RegistrationForm, ResendVerificationForm
from .tokens import account_activation_token

logger = logging.getLogger(__name__)


def send_verification_email(request, user):
    """
    Generate secure activation token and send verification email.
    Uses SITE_URL if defined (for production), otherwise request.build_absolute_uri.
    """
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = account_activation_token.make_token(user)

    base_url = getattr(settings, 'SITE_URL', '').rstrip('/')
    if not base_url and request:
        base_url = request.build_absolute_uri('/')[:-1]

    activation_url = f"{base_url}/accounts/activate/{uid}/{token}/"

    context = {
        'user': user,
        'activation_url': activation_url,
    }

    subject = 'Verify your SecureLab account'
    text_content = render_to_string('accounts/activation_email.txt', context)
    html_content = render_to_string('accounts/activation_email.html', context)

    send_mail(
        subject=subject,
        message=text_content,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        html_message=html_content,
        fail_silently=False,
    )


def register(request):
    """
    Handle user registration with email verification.
    New accounts are set to inactive until email is confirmed.
    """
    if request.user.is_authenticated:
        return redirect('dashboard:home')

    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # Must verify email to activate
            user.save()

            try:
                send_verification_email(request, user)
                messages.success(
                    request,
                    'Registration successful! We have sent a verification link to your email address. '
                    'Please check your inbox (and spam folder) to activate your account.'
                )
                return redirect('accounts:verification_sent')
            except Exception as exc:
                logger.exception(
                    'SMTP error delivering verification email to user %s (%s): %s',
                    user.username,
                    user.email,
                    exc,
                )
                messages.error(
                    request,
                    'Your account was created, but we encountered an error delivering the verification email via SMTP. '
                    'Please verify your SMTP settings or request a new verification email below.'
                )
                return redirect('accounts:resend_verification')
    else:
        form = RegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


def activate(request, uidb64, token):
    """
    Verify single-use token and activate the user's account.
    Once activated, the token becomes invalid for reuse.
    """
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and account_activation_token.check_token(user, token):
        user.is_active = True
        user.save()
        messages.success(request, 'Your email has been verified! You can now log in.')
        return render(request, 'accounts/activation_success.html', {'user': user})
    else:
        return render(request, 'accounts/activation_invalid.html')


def verification_sent(request):
    """Display information page after verification email is sent."""
    return render(request, 'accounts/verification_sent.html')


def resend_verification(request):
    """
    Allow users to request a new verification email.
    Explicitly handles errors so SMTP failures are not silently hidden.
    """
    if request.user.is_authenticated:
        return redirect('dashboard:home')

    if request.method == 'POST':
        form = ResendVerificationForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            user = User.objects.filter(email__iexact=email).first()

            if user:
                if user.is_active:
                    messages.info(
                        request,
                        'This account has already been verified. You can log in directly.'
                    )
                    return redirect('accounts:login')
                else:
                    try:
                        send_verification_email(request, user)
                        messages.success(
                            request,
                            f'A fresh verification link has been sent to {email}. Please check your inbox.'
                        )
                        return redirect('accounts:verification_sent')
                    except Exception as exc:
                        logger.exception('SMTP error resending verification email to %s: %s', email, exc)
                        messages.error(
                            request,
                            'We encountered an SMTP error trying to send the verification email. '
                            'Please verify your mail server settings and try again.'
                        )
                        return render(request, 'accounts/resend_verification.html', {'form': form})
            else:
                # Neutral response for non-existent emails to prevent user enumeration
                messages.info(
                    request,
                    'If an unverified account is registered with this email address, '
                    'a new verification link has been sent.'
                )
                return redirect('accounts:verification_sent')
    else:
        form = ResendVerificationForm()

    return render(request, 'accounts/resend_verification.html', {'form': form})
