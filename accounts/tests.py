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


class AdminLoginTests(TestCase):
    """Tests for the dedicated administrator login portal at /accounts/admin-login/."""

    def setUp(self):
        self.client = Client()
        self.admin_login_url = reverse('accounts:admin_login')
        self.admin_panel_url = reverse('dashboard:admin_dashboard')
        self.user_login_url = reverse('accounts:login')

        # Staff (admin) account
        self.admin_user = User.objects.create_user(
            username='adminstaff',
            email='admin@example.com',
            password='AdminPass123!',
            is_active=True,
            is_staff=True,
        )
        # Regular (non-staff) account
        self.regular_user = User.objects.create_user(
            username='regularjoe',
            email='joe@example.com',
            password='UserPass123!',
            is_active=True,
            is_staff=False,
        )

    # ── GET ──────────────────────────────────────────────────────────────────

    def test_admin_login_page_renders_for_anonymous_user(self):
        """GET /accounts/admin-login/ returns 200 for unauthenticated visitors."""
        response = self.client.get(self.admin_login_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Administrator Portal')
        self.assertContains(response, 'Sign In to Admin Portal')

    # ── Successful admin login ────────────────────────────────────────────────

    def test_staff_user_can_log_in_via_admin_portal_and_lands_on_admin_panel(self):
        """A valid staff account reaches /dashboard/admin-panel/ after login."""
        response = self.client.post(self.admin_login_url, {
            'username': 'adminstaff',
            'password': 'AdminPass123!',
        })
        self.assertRedirects(response, self.admin_panel_url)
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.admin_user.pk)

    # ── Non-staff rejection ───────────────────────────────────────────────────

    def test_non_staff_user_is_rejected_with_clear_error(self):
        """A regular user posting correct credentials is rejected and NOT logged in."""
        response = self.client.post(self.admin_login_url, {
            'username': 'regularjoe',
            'password': 'UserPass123!',
        })
        # Page re-renders (200) — user is not redirected to admin panel
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(response, 'Access denied')

    # ── Bad credentials ───────────────────────────────────────────────────────

    def test_wrong_password_shows_error_and_does_not_log_in(self):
        """Bad credentials show an error and no session is created."""
        response = self.client.post(self.admin_login_url, {
            'username': 'adminstaff',
            'password': 'WrongPassword!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    # ── Admin panel access control ────────────────────────────────────────────

    def test_admin_panel_redirects_anonymous_to_admin_login(self):
        """An unauthenticated request to /dashboard/admin-panel/ redirects to admin login."""
        response = self.client.get(self.admin_panel_url)
        # Django @user_passes_test with custom login_url redirects to that URL
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/admin-login/', response['Location'])

    def test_admin_panel_redirects_non_staff_to_admin_login(self):
        """A logged-in regular user hitting /dashboard/admin-panel/ is sent to admin login."""
        self.client.login(username='regularjoe', password='UserPass123!')
        response = self.client.get(self.admin_panel_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/admin-login/', response['Location'])

    def test_admin_panel_accessible_to_staff_user(self):
        """A logged-in staff user can access /dashboard/admin-panel/ directly."""
        self.client.login(username='adminstaff', password='AdminPass123!')
        response = self.client.get(self.admin_panel_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin Management Console')

    # ── Loop-prevention (already-authenticated visitors) ─────────────────────

    def test_logged_in_staff_visiting_admin_login_redirects_to_panel(self):
        """An already-authenticated staff user is forwarded straight to the admin panel."""
        self.client.login(username='adminstaff', password='AdminPass123!')
        response = self.client.get(self.admin_login_url)
        self.assertRedirects(response, self.admin_panel_url)

    def test_logged_in_regular_user_visiting_admin_login_sees_access_error(self):
        """
        An authenticated regular user visiting the admin login page sees an
        'access denied' / regular-user notice on the page and is NOT redirected
        to their own dashboard (no loop).
        """
        self.client.login(username='regularjoe', password='UserPass123!')
        response = self.client.get(self.admin_login_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'regular user')

    def test_logged_in_regular_user_can_switch_to_staff_via_admin_login(self):
        """
        If an already-authenticated regular user enters valid staff credentials
        on the admin login page, they are switched to the staff session and
        redirected cleanly to the admin panel without leftover error messages.
        """
        self.client.login(username='regularjoe', password='UserPass123!')
        response = self.client.post(
            self.admin_login_url,
            {'username': 'adminstaff', 'password': 'AdminPass123!'},
            follow=True,
        )
        self.assertRedirects(response, self.admin_panel_url)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.admin_user.pk)
        self.assertNotContains(response, 'regular user')

    def test_non_admin_next_parameter_does_not_bypass_admin_panel_redirect(self):
        """Admin login redirects to /dashboard/admin-panel/ even if ?next=/dashboard/ is supplied."""
        response = self.client.post(
            f'{self.admin_login_url}?next=/dashboard/',
            {'username': 'adminstaff', 'password': 'AdminPass123!'},
        )
        self.assertRedirects(response, self.admin_panel_url)

    def test_admin_sub_views_redirect_non_staff_to_admin_login(self):
        """Admin reply and status update views enforce is_staff and redirect to admin login."""
        self.client.login(username='regularjoe', password='UserPass123!')
        reply_resp = self.client.get(reverse('dashboard:admin_reply', kwargs={'pk': 1}))
        status_resp = self.client.get(reverse('dashboard:update_status', kwargs={'pk': 1}))
        self.assertEqual(reply_resp.status_code, 302)
        self.assertIn('/accounts/admin-login/', reply_resp['Location'])
        self.assertEqual(status_resp.status_code, 302)
        self.assertIn('/accounts/admin-login/', status_resp['Location'])

    # ── Normal user login unaffected ──────────────────────────────────────────

    def test_normal_login_still_works_for_regular_user(self):
        """The standard /accounts/login/ still authenticates ordinary users."""
        response = self.client.post(self.user_login_url, {
            'username': 'regularjoe',
            'password': 'UserPass123!',
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn('_auth_user_id', self.client.session)
