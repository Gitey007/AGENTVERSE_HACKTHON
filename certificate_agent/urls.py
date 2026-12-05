"""
URL configuration for certificate_agent project.
"""

from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from django.conf import settings
from django.conf.urls.static import static


class OrganizerLoginView(auth_views.LoginView):
    template_name = 'registration/login.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        show_demo = getattr(settings, 'SHOW_DEMO_CREDENTIALS', settings.DEBUG)
        ctx['show_demo_credentials'] = show_demo
        if show_demo:
            ctx['demo_username'] = getattr(settings, 'ADMIN_SEED_USERNAME', 'admin')
            ctx['demo_password'] = getattr(settings, 'ADMIN_SEED_PASSWORD', '')
        return ctx


urlpatterns = [
    path('admin/', admin.site.urls),
    
    # Django Built-in Authentication for Organizers
    path('login/', OrganizerLoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    
    # Core Application Routes
    path('', include('certificates.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
