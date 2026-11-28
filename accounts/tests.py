import re
from django.test import TestCase, SimpleTestCase, Client, override_settings
from django.urls import reverse
from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes

from accounts.apps import check_email_configuration
from accounts.tokens import account_activation_token
from securelab.settings import build_email_settings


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
    """Tests for the dedicated email-based administrator login portal at /accounts/admin-login/."""

    def setUp(self):
        self.client = Client()
        self.admin_login_url = reverse('accounts:admin_login')
        self.admin_panel_url = reverse('dashboard:admin_dashboard')
        self.user_login_url = reverse('accounts:login')

        # Active staff (admin) account
        self.admin_user = User.objects.create_user(
            username='adminstaff',
            email='admin@example.com',
            password='AdminPass123!',
            is_active=True,
            is_staff=True,
        )
        # Inactive staff account
        self.inactive_admin = User.objects.create_user(
            username='inactiveadmin',
            email='inactive-admin@example.com',
            password='AdminPass123!',
            is_active=False,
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

    def test_admin_login_page_renders_email_toggle_and_forgot_password(self):
        """GET /accounts/admin-login/ renders email field, eye toggle, and Forgot Password link."""
        response = self.client.get(self.admin_login_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Administrator Portal')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'type="email"')
        self.assertNotContains(response, 'name="username"')
        self.assertContains(response, 'id="toggleAdminPassword"')
        self.assertContains(response, 'aria-label="Show password"')
        self.assertContains(response, 'aria-pressed="false"')
        self.assertContains(response, 'bi-eye')
        self.assertContains(response, reverse('accounts:admin_password_reset'))
        self.assertContains(response, 'Forgot Password?')

    # ── Successful admin login ────────────────────────────────────────────────

    def test_staff_user_can_log_in_by_email_and_lands_on_admin_panel(self):
        """An active staff account authenticates via email (case-insensitive) and lands on /dashboard/admin-panel/."""
        response = self.client.post(self.admin_login_url, {
            'email': 'Admin@Example.com',
            'password': 'AdminPass123!',
        })
        self.assertRedirects(response, self.admin_panel_url)
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.admin_user.pk)

    # ── Non-staff & inactive rejection ────────────────────────────────────────

    def test_non_staff_user_is_rejected_with_clear_error(self):
        """A regular user posting correct email/password is rejected and NOT logged in."""
        response = self.client.post(self.admin_login_url, {
            'email': 'joe@example.com',
            'password': 'UserPass123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(response, 'Access denied')

    def test_inactive_staff_user_cannot_log_in(self):
        """An inactive staff account (is_active=False) is rejected."""
        response = self.client.post(self.admin_login_url, {
            'email': 'inactive-admin@example.com',
            'password': 'AdminPass123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    # ── Bad credentials ───────────────────────────────────────────────────────

    def test_wrong_password_shows_error_and_does_not_log_in(self):
        """Bad credentials show an error and no session is created."""
        response = self.client.post(self.admin_login_url, {
            'email': 'admin@example.com',
            'password': 'WrongPassword!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(response, 'Invalid email address or password')

    # ── Admin panel access control ────────────────────────────────────────────

    def test_admin_panel_redirects_anonymous_to_admin_login(self):
        """An unauthenticated request to /dashboard/admin-panel/ redirects to admin login."""
        response = self.client.get(self.admin_panel_url)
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
        An authenticated regular user visiting the admin login page sees a
        regular-user notice on the page and is NOT redirected to their own
        dashboard (no loop).
        """
        self.client.login(username='regularjoe', password='UserPass123!')
        response = self.client.get(self.admin_login_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'regular user')

    def test_logged_in_regular_user_can_switch_to_staff_via_admin_login(self):
        """
        If an already-authenticated regular user enters valid staff email/password
        on the admin login page, they are switched to the staff session and
        redirected cleanly to the admin panel without leftover warning messages.
        """
        self.client.login(username='regularjoe', password='UserPass123!')
        response = self.client.post(
            self.admin_login_url,
            {'email': 'admin@example.com', 'password': 'AdminPass123!'},
            follow=True,
        )
        self.assertRedirects(response, self.admin_panel_url)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.admin_user.pk)
        self.assertNotContains(response, 'regular user')

    def test_non_admin_next_parameter_does_not_bypass_admin_panel_redirect(self):
        """Admin login redirects to /dashboard/admin-panel/ even if ?next=/dashboard/ is supplied."""
        response = self.client.post(
            f'{self.admin_login_url}?next=/dashboard/',
            {'email': 'admin@example.com', 'password': 'AdminPass123!'},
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
        """The standard /accounts/login/ still authenticates ordinary users by username."""
        response = self.client.post(self.user_login_url, {
            'username': 'regularjoe',
            'password': 'UserPass123!',
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn('_auth_user_id', self.client.session)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AdminPasswordResetTests(TestCase):
    """Tests for the separate administrator-only password reset flow."""

    def setUp(self):
        self.client = Client()
        self.admin_reset_url = reverse('accounts:admin_password_reset')
        self.admin_reset_done_url = reverse('accounts:admin_password_reset_done')
        self.admin_reset_complete_url = reverse('accounts:admin_password_reset_complete')
        self.admin_login_url = reverse('accounts:admin_login')

        self.admin_user = User.objects.create_user(
            username='adminstaff',
            email='admin@example.com',
            password='OldAdminPassword123!',
            is_active=True,
            is_staff=True,
        )
        self.inactive_admin = User.objects.create_user(
            username='inactiveadmin',
            email='inactive-admin@example.com',
            password='OldAdminPassword123!',
            is_active=False,
            is_staff=True,
        )
        self.regular_user = User.objects.create_user(
            username='regularjoe',
            email='joe@example.com',
            password='RegularPassword123!',
            is_active=True,
            is_staff=False,
        )

    def test_admin_password_reset_request_page_renders(self):
        """GET /accounts/admin-password-reset/ returns 200."""
        response = self.client.get(self.admin_reset_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin Password Reset')

    def test_active_staff_receives_admin_reset_email_and_can_reset_password(self):
        """
        Active staff user receives a single-use reset link, sets a new password,
        logs in at /accounts/admin-login/, and cannot reuse the same token.
        """
        mail.outbox = []
        response = self.client.post(self.admin_reset_url, {
            'email': 'admin@example.com',
        })
        self.assertRedirects(response, self.admin_reset_done_url)
        self.assertEqual(len(mail.outbox), 1)

        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.to, ['admin@example.com'])
        match = re.search(
            r'/accounts/admin-password-reset-confirm/([^/]+)/([^/]+)/',
            sent_email.body,
        )
        self.assertIsNotNone(match, 'Admin reset link must be present in email body.')
        uidb64, token = match.group(1), match.group(2)

        confirm_url = reverse(
            'accounts:admin_password_reset_confirm',
            kwargs={'uidb64': uidb64, 'token': token},
        )
        # First GET stores token in session and redirects to set-password form
        get_resp = self.client.get(confirm_url)
        self.assertEqual(get_resp.status_code, 302)
        set_password_url = get_resp.url

        # Confirm page also renders accessible password visibility toggles
        form_page = self.client.get(set_password_url)
        self.assertEqual(form_page.status_code, 200)
        self.assertContains(form_page, 'js-pw-toggle')

        # Submit new password
        post_resp = self.client.post(set_password_url, {
            'new_password1': 'NewAdminSecret987!',
            'new_password2': 'NewAdminSecret987!',
        })
        self.assertRedirects(post_resp, self.admin_reset_complete_url)

        # Old password no longer works
        old_login = self.client.post(self.admin_login_url, {
            'email': 'admin@example.com',
            'password': 'OldAdminPassword123!',
        })
        self.assertEqual(old_login.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

        # New password works
        new_login = self.client.post(self.admin_login_url, {
            'email': 'admin@example.com',
            'password': 'NewAdminSecret987!',
        })
        self.assertRedirects(new_login, reverse('dashboard:admin_dashboard'))

        # Token cannot be reused
        reuse_resp = self.client.get(confirm_url)
        self.assertEqual(reuse_resp.status_code, 200)
        self.assertContains(reuse_resp, 'Invalid or Expired Link')

    def test_expired_admin_reset_token_is_rejected(self):
        """An expired administrator reset token is rejected."""
        mail.outbox = []
        self.client.post(self.admin_reset_url, {'email': 'admin@example.com'})
        self.assertEqual(len(mail.outbox), 1)
        match = re.search(
            r'/accounts/admin-password-reset-confirm/([^/]+)/([^/]+)/',
            mail.outbox[0].body,
        )
        confirm_url = reverse(
            'accounts:admin_password_reset_confirm',
            kwargs={'uidb64': match.group(1), 'token': match.group(2)},
        )

        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            expired_resp = self.client.get(confirm_url)
            self.assertEqual(expired_resp.status_code, 200)
            self.assertContains(expired_resp, 'Invalid or Expired Link')

    def test_non_staff_inactive_and_unknown_emails_send_no_email_and_show_generic_response(self):
        """
        Ordinary users, inactive staff, and unknown emails receive NO reset email
        through the admin reset flow and all get the same generic redirect.
        """
        for email in ('joe@example.com', 'inactive-admin@example.com', 'missing@example.com'):
            mail.outbox = []
            response = self.client.post(self.admin_reset_url, {'email': email})
            self.assertRedirects(response, self.admin_reset_done_url)
            self.assertEqual(len(mail.outbox), 0, f'No admin reset email should be sent for {email}')

    def test_ordinary_user_token_cannot_be_used_on_admin_reset_confirm(self):
        """A token generated from normal user reset cannot reset a non-staff user on the admin confirm endpoint."""
        mail.outbox = []
        self.client.post(reverse('accounts:password_reset'), {'email': 'joe@example.com'})
        self.assertEqual(len(mail.outbox), 1)
        match = re.search(
            r'/accounts/password-reset-confirm/([^/]+)/([^/]+)/',
            mail.outbox[0].body,
        )
        self.assertIsNotNone(match)

        admin_confirm_url = reverse(
            'accounts:admin_password_reset_confirm',
            kwargs={'uidb64': match.group(1), 'token': match.group(2)},
        )
        resp = self.client.get(admin_confirm_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Invalid or Expired Link')


class EmailConfigurationTests(SimpleTestCase):
    """Tests for Gmail SMTP environment variable parsing and sender resolution."""

    def test_reads_all_seven_email_env_vars_with_proper_types(self):
        cfg = build_email_settings({
            'EMAIL_BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
            'EMAIL_HOST': 'smtp.gmail.com',
            'EMAIL_PORT': '587',
            'EMAIL_USE_TLS': 'True',
            'EMAIL_HOST_USER': 'itxmohsin70mpr@gmail.com',
            'EMAIL_HOST_PASSWORD': 'app-password-placeholder',
            'DEFAULT_FROM_EMAIL': 'SecureLab <itxmohsin70mpr@gmail.com>',
        })
        self.assertEqual(cfg['EMAIL_BACKEND'], 'django.core.mail.backends.smtp.EmailBackend')
        self.assertEqual(cfg['EMAIL_HOST'], 'smtp.gmail.com')
        self.assertIs(type(cfg['EMAIL_PORT']), int)
        self.assertEqual(cfg['EMAIL_PORT'], 587)
        self.assertIs(type(cfg['EMAIL_USE_TLS']), bool)
        self.assertTrue(cfg['EMAIL_USE_TLS'])
        self.assertEqual(cfg['EMAIL_HOST_USER'], 'itxmohsin70mpr@gmail.com')
        self.assertEqual(cfg['EMAIL_HOST_PASSWORD'], 'app-password-placeholder')
        self.assertEqual(cfg['DEFAULT_FROM_EMAIL'], 'SecureLab <itxmohsin70mpr@gmail.com>')
        self.assertEqual(cfg['SERVER_EMAIL'], 'itxmohsin70mpr@gmail.com')

    def test_blank_or_webmaster_default_from_falls_back_to_configured_gmail_user(self):
        for raw_from in ('', '   ', 'webmaster@localhost'):
            cfg = build_email_settings({
                'EMAIL_HOST_USER': 'itxmohsin70mpr@gmail.com',
                'EMAIL_HOST_PASSWORD': 'app-password-placeholder',
                'DEFAULT_FROM_EMAIL': raw_from,
            })
            self.assertEqual(cfg['DEFAULT_FROM_EMAIL'], 'SecureLab <itxmohsin70mpr@gmail.com>')
            self.assertNotIn('webmaster@localhost', cfg['DEFAULT_FROM_EMAIL'])
            self.assertNotIn('webmaster@localhost', cfg['SERVER_EMAIL'])

    def test_handles_empty_defaults_whitespace_and_quotes(self):
        cfg = build_email_settings({
            'EMAIL_BACKEND': '',
            'EMAIL_HOST': ' "smtp.gmail.com" ',
            'EMAIL_PORT': ' 587 ',
            'EMAIL_USE_TLS': ' yes ',
            'EMAIL_HOST_USER': ' itxmohsin70mpr@gmail.com ',
            'EMAIL_HOST_PASSWORD': '  app-password-placeholder  ',
        })
        self.assertEqual(cfg['EMAIL_BACKEND'], 'django.core.mail.backends.smtp.EmailBackend')
        self.assertEqual(cfg['EMAIL_HOST'], 'smtp.gmail.com')
        self.assertEqual(cfg['EMAIL_PORT'], 587)
        self.assertTrue(cfg['EMAIL_USE_TLS'])
        self.assertEqual(cfg['EMAIL_HOST_USER'], 'itxmohsin70mpr@gmail.com')
        self.assertEqual(cfg['EMAIL_HOST_PASSWORD'], 'app-password-placeholder')

    def test_boolean_and_port_validation(self):
        for false_val in ('false', 'False', '0', 'no', 'off'):
            cfg = build_email_settings({'EMAIL_USE_TLS': false_val})
            self.assertFalse(cfg['EMAIL_USE_TLS'])

        with self.assertRaises(ImproperlyConfigured):
            build_email_settings({'EMAIL_PORT': 'not-a-port'})

        with self.assertRaises(ImproperlyConfigured):
            build_email_settings({'EMAIL_USE_TLS': 'invalid-bool'})

    def test_never_defaults_to_webmaster_at_localhost_when_unconfigured(self):
        cfg = build_email_settings({})
        self.assertNotEqual(cfg['DEFAULT_FROM_EMAIL'], 'webmaster@localhost')
        self.assertNotEqual(cfg['SERVER_EMAIL'], 'webmaster@localhost')

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
        EMAIL_HOST_USER='',
        EMAIL_HOST_PASSWORD='',
    )
    def test_system_check_warns_when_smtp_credentials_missing(self):
        warnings = check_email_configuration(None)
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].id, 'accounts.W001')
        self.assertIn('EMAIL_HOST_USER', warnings[0].msg)
        self.assertIn('EMAIL_HOST_PASSWORD', warnings[0].msg)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
        EMAIL_HOST_USER='itxmohsin70mpr@gmail.com',
        EMAIL_HOST_PASSWORD='configured-placeholder',
    )
    def test_system_check_passes_when_smtp_credentials_present(self):
        self.assertEqual(check_email_configuration(None), [])


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='SecureLab <itxmohsin70mpr@gmail.com>',
)
class EmailSenderAddressTests(TestCase):
    """Verify verification and password-reset flows use settings.DEFAULT_FROM_EMAIL."""

    def setUp(self):
        self.client = Client()
        self.staff_user = User.objects.create_user(
            username='staffsender',
            email='itxmohsin70mpr@gmail.com',
            password='StaffPassword123!',
            is_active=True,
            is_staff=True,
        )
        self.regular_user = User.objects.create_user(
            username='regularsender',
            email='regular@example.com',
            password='RegularPassword123!',
            is_active=True,
            is_staff=False,
        )

    def test_verification_and_reset_emails_use_configured_sender_not_webmaster(self):
        mail.outbox = []
        self.client.post(reverse('accounts:register'), {
            'username': 'newverifyuser',
            'email': 'newverify@example.com',
            'password1': 'StrongSecret123!',
            'password2': 'StrongSecret123!',
        })
        self.client.post(reverse('accounts:password_reset'), {
            'email': 'regular@example.com',
        })
        self.client.post(reverse('accounts:admin_password_reset'), {
            'email': 'itxmohsin70mpr@gmail.com',
        })

        self.assertEqual(len(mail.outbox), 3)
        for sent in mail.outbox:
            self.assertEqual(sent.from_email, 'SecureLab <itxmohsin70mpr@gmail.com>')
            self.assertNotIn('webmaster@localhost', sent.from_email)
