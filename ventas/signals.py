"""Registro de ingresos, salidas e intentos fallidos en la auditoría."""
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .accesos import auditar, ip_de
from .models import Auditoria


@receiver(user_logged_in)
def al_ingresar(sender, request, user, **kwargs):
    auditar(request, "LOGIN", "usuario", user.pk, usuario=user)


@receiver(user_logged_out)
def al_salir(sender, request, user, **kwargs):
    if user is not None:
        auditar(request, "LOGOUT", "usuario", user.pk, usuario=user)


@receiver(user_login_failed)
def al_fallar(sender, credentials, request=None, **kwargs):
    Auditoria.objects.create(usuario=None, accion="LOGIN_FALLIDO", entidad="usuario",
                             entidad_id=str(credentials.get("username", ""))[:100],
                             ip=ip_de(request) if request else None)
