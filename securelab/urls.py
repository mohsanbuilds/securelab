"""
Root URL configuration for securelab project.
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.shortcuts import redirect


def root_redirect(request):
    """Redirect root visitors to dashboard if authenticated, or login."""
    if request.user.is_authenticated:
        return redirect('dashboard:home')
    return redirect('accounts:login')


urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('dashboard/', include('dashboard.urls')),
    path('', root_redirect, name='root'),
]

# Serve media files in development only
if settings.DEBUG:
    from django.conf.urls.static import static
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
