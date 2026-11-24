import re
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.contrib.auth.models import User
from django.core import mail
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes

from accounts.tokens import account_activation_token


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AccountsEmailVerificationAndAuthTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.register_url = reverse('accounts:register')
        self.login_url = reverse('accounts:login')
        self.logout_url = reverse('accounts:logout')
        self.resend_url = reverse('accounts:resend_verification')
        self.password_reset_url = reverse('accounts:password_reset')

        # Create an already verified user
        self.verified_user = User.objects.create_user(
            username='verified_user',
            email='verified@example.com',
            password='InitialPassword123!',
            is_active=True,
        )

    def test_signup_creates_inactive_user_and_sends_verification_email(self):
        """1. Signup sends a verification email and leaves user inactive."""
        mail.outbox = []
        response = self.client.post(self.register_url, {
            'username': 'fresh_user',
            'email': 'fresh@example.com',
            'password1': 'StrongSecret123!',
            'password2': 'StrongSecret123!',
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('accounts:verification_sent'))

        user = User.objects.get(username='fresh_user')
        self.assertFalse(user.is_active, "New user must remain inactive until email is verified.")

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertIn(user.email, email.to)
        self.assertIn('/accounts/activate/', email.body)

    def test_unverified_user_cannot_log_in(self):
        """2. Unverified users cannot log in and receive an informative warning."""
        unverified_user = User.objects.create_user(
            username='unverified_user',
            email='unverified@example.com',
            password='Password123!',
            is_active=False,
        )

        response = self.client.post(self.login_url, {
            'username': 'unverified_user',
            'password': 'Password123!',
        })
        # Login form re-renders with error (status 200)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(response, 'account has not been activated yet')
        self.assertContains(response, reverse('accounts:resend_verification'))

    def test_confirmation_link_activates_account_and_prevents_token_reuse(self):
        """3. Clicking confirmation link activates account; token cannot be reused."""
        user = User.objects.create_user(
            username='pending_user',
            email='pending@example.com',
            password='Password123!',
            is_active=False,
        )

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = account_activation_token.make_token(user)
        activate_url = reverse('accounts:activate', kwargs={'uidb64': uid, 'token': token})

        # First click: activates account
        response = self.client.get(activate_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Email Verified Successfully')

        user.refresh_from_db()
        self.assertTrue(user.is_active, "User must be active after clicking valid activation link.")

        # Second click: token is now invalid because user.is_active changed
        reuse_response = self.client.get(activate_url)
        self.assertEqual(reuse_response.status_code, 200)
        self.assertContains(reuse_response, 'Activation Link Expired or Invalid')

    def test_verified_user_can_log_in_and_out(self):
        """4. Verified users can log in and log out."""
        login_response = self.client.post(self.login_url, {
            'username': 'verified_user',
            'password': 'InitialPassword123!',
        })
        self.assertEqual(login_response.status_code, 302)
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.verified_user.pk)

        logout_response = self.client.post(self.logout_url)
        self.assertEqual(logout_response.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_resend_verification_email_for_inactive_user(self):
        """Resend verification sends an email for inactive users."""
        inactive_user = User.objects.create_user(
            username='need_link',
            email='need_link@example.com',
            password='Password123!',
            is_active=False,
        )
        mail.outbox = []
        response = self.client.post(self.resend_url, {
            'email': 'need_link@example.com',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('need_link@example.com', mail.outbox[0].to)

    def test_forgot_password_sends_reset_email(self):
        """5. Forgot-password sends a reset email with secure token."""
        mail.outbox = []
        response = self.client.post(self.password_reset_url, {
            'email': 'verified@example.com',
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('accounts:password_reset_done'))

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertIn('verified@example.com', email.to)
        self.assertIn('/accounts/password-reset-confirm/', email.body)

    def test_reset_link_allows_password_change_and_invalidates_old_password(self):
        """6 & 7. Reset link allows password change, old password no longer works."""
        # 1) Request reset email
        mail.outbox = []
        self.client.post(self.password_reset_url, {'email': 'verified@example.com'})
        self.assertEqual(len(mail.outbox), 1)

        # 2) Extract uid and token from email body
        email_body = mail.outbox[0].body
        match = re.search(r'/accounts/password-reset-confirm/([^/]+)/([^/]+)/', email_body)
        self.assertIsNotNone(match, "Password reset link must be present in email body.")
        uidb64, token = match.group(1), match.group(2)

        confirm_url = reverse('accounts:password_reset_confirm', kwargs={'uidb64': uidb64, 'token': token})

        # 3) First visit the confirm URL (Django validates token and sets session token)
        get_response = self.client.get(confirm_url)
        self.assertEqual(get_response.status_code, 302)
        set_password_url = get_response.url

        # 4) Submit new password form
        change_response = self.client.post(set_password_url, {
            'new_password1': 'BrandNewPassword987!',
            'new_password2': 'BrandNewPassword987!',
        })
        self.assertEqual(change_response.status_code, 302)
        self.assertRedirects(change_response, reverse('accounts:password_reset_complete'))

        # 5) Verify old password fails
        old_login = self.client.post(self.login_url, {
            'username': 'verified_user',
            'password': 'InitialPassword123!',
        })
        self.assertEqual(old_login.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

        # 6) Verify new password succeeds
        new_login = self.client.post(self.login_url, {
            'username': 'verified_user',
            'password': 'BrandNewPassword987!',
        })
        self.assertEqual(new_login.status_code, 302)
        self.assertIn('_auth_user_id', self.client.session)
