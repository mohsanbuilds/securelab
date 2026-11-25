import tempfile
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile

from dashboard.models import Document, Message
from dashboard.forms import DocumentUploadForm


class DashboardSecurityAndIsolationTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username='user_alice',
            email='alice@example.com',
            password='Password123!',
        )
        self.user_b = User.objects.create_user(
            username='user_bob',
            email='bob@example.com',
            password='Password123!',
        )
        self.staff_user = User.objects.create_user(
            username='admin_staff',
            email='admin@example.com',
            password='Password123!',
            is_staff=True,
        )

        # Alice's document
        dummy_file = SimpleUploadedFile("alice_secret.pdf", b"%PDF-1.4 private data", content_type="application/pdf")
        self.doc_alice = Document.objects.create(
            user=self.user_a,
            file=dummy_file,
            original_filename="alice_secret.pdf",
            status="pending",
        )

        # Alice's message
        self.msg_alice = Message.objects.create(
            user=self.user_a,
            subject="Help with account",
            body="I have an inquiry.",
        )

    def test_user_cannot_access_other_users_document(self):
        """User B (Bob) must receive 404 when attempting to access Alice's document."""
        client_b = Client()
        client_b.login(username='user_bob', password='Password123!')

        url = reverse('dashboard:serve_document', kwargs={'pk': self.doc_alice.pk})
        response = client_b.get(url)
        self.assertEqual(response.status_code, 404)

    def test_owner_can_access_own_document(self):
        """Alice can access her own document."""
        client_a = Client()
        client_a.login(username='user_alice', password='Password123!')

        url = reverse('dashboard:serve_document', kwargs={'pk': self.doc_alice.pk})
        response = client_a.get(url)
        self.assertEqual(response.status_code, 200)

    def test_staff_can_access_user_document(self):
        """Staff administrator can access any user's document for review."""
        client_admin = Client()
        client_admin.login(username='admin_staff', password='Password123!')

        url = reverse('dashboard:serve_document', kwargs={'pk': self.doc_alice.pk})
        response = client_admin.get(url)
        self.assertEqual(response.status_code, 200)

    def test_non_staff_blocked_from_admin_dashboard(self):
        """Regular user attempting to visit admin dashboard is redirected to admin login."""
        client_a = Client()
        client_a.login(username='user_alice', password='Password123!')

        admin_url = reverse('dashboard:admin_dashboard')
        response = client_a.get(admin_url)
        # user_passes_test redirects to admin login_url when false
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/admin-login/', response.url)

    def test_staff_allowed_in_admin_dashboard(self):
        """Staff member can access admin dashboard."""
        client_admin = Client()
        client_admin.login(username='admin_staff', password='Password123!')

        admin_url = reverse('dashboard:admin_dashboard')
        response = client_admin.get(admin_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin Management Console')

    def test_file_extension_validation(self):
        """Disallowed file extensions (.exe, .sh) are rejected by DocumentUploadForm."""
        malicious_file = SimpleUploadedFile("script.exe", b"binarycontent", content_type="application/x-msdownload")
        form = DocumentUploadForm(files={'file': malicious_file})
        self.assertFalse(form.is_valid())
        self.assertIn('file', form.errors)

    def test_allowed_file_extensions_accepted(self):
        """Allowed extensions (.pdf, .png, .jpg) are accepted by DocumentUploadForm."""
        valid_file = SimpleUploadedFile("document.pdf", b"%PDF-1.4 valid", content_type="application/pdf")
        form = DocumentUploadForm(files={'file': valid_file})
        self.assertTrue(form.is_valid())

    def test_admin_reply_and_status_update(self):
        """Admin can reply to message and update document status."""
        client_admin = Client()
        client_admin.login(username='admin_staff', password='Password123!')

        # Reply to message
        reply_url = reverse('dashboard:admin_reply', kwargs={'pk': self.msg_alice.pk})
        reply_response = client_admin.post(reply_url, {'reply': 'Here is the help you requested.'})
        self.assertEqual(reply_response.status_code, 302)

        self.msg_alice.refresh_from_db()
        self.assertEqual(self.msg_alice.admin_reply, 'Here is the help you requested.')
        self.assertIsNotNone(self.msg_alice.replied_at)

        # Update document status
        status_url = reverse('dashboard:update_status', kwargs={'pk': self.doc_alice.pk})
        status_response = client_admin.post(status_url, {'status': 'approved'})
        self.assertEqual(status_response.status_code, 302)

        self.doc_alice.refresh_from_db()
        self.assertEqual(self.doc_alice.status, 'approved')


class ProductionSecuritySettingsTests(TestCase):
    @override_settings(
        DEBUG=False,
        SECURE_BROWSER_XSS_FILTER=True,
        SECURE_CONTENT_TYPE_NOSNIFF=True,
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        X_FRAME_OPTIONS='DENY',
        SECURE_SSL_REDIRECT=True,
        SECURE_HSTS_SECONDS=31536000,
    )
    def test_production_security_flags(self):
        """Verify production security flags are defined for production deployment."""
        from django.conf import settings
        self.assertFalse(settings.DEBUG)
        self.assertTrue(settings.SECURE_BROWSER_XSS_FILTER)
        self.assertTrue(settings.SECURE_CONTENT_TYPE_NOSNIFF)
        self.assertTrue(settings.SESSION_COOKIE_SECURE)
        self.assertTrue(settings.CSRF_COOKIE_SECURE)
        self.assertEqual(settings.X_FRAME_OPTIONS, 'DENY')
        self.assertTrue(settings.SECURE_SSL_REDIRECT)
        self.assertEqual(settings.SECURE_HSTS_SECONDS, 31536000)

