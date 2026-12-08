"""Autenticación con bloqueo temporal tras varios intentos fallidos."""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.utils import timezone

from . import reglas


class RespaldoControlIntentos(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None
        Usuario = get_user_model()
        try:
            usuario = Usuario.objects.get(nombre_usuario=username)
        except Usuario.DoesNotExist:
            # Se hace igual un cálculo de hash para que el tiempo de respuesta no delate si el usuario existe.
            Usuario().set_password(password)
            return None

        ahora = timezone.now()
        if reglas.esta_bloqueado(usuario.bloqueado_hasta, ahora):
            return None
        if usuario.check_password(password) and self.user_can_authenticate(usuario):
            if usuario.intentos_fallidos or usuario.bloqueado_hasta:
                usuario.intentos_fallidos = 0
                usuario.bloqueado_hasta = None
                usuario.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
            return usuario

        usuario.intentos_fallidos, usuario.bloqueado_hasta = reglas.registrar_intento_fallido(usuario.intentos_fallidos, ahora)
        usuario.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
        return None

    def get_user(self, user_id):
        Usuario = get_user_model()
        try:
            usuario = Usuario.objects.get(pk=user_id)
        except (Usuario.DoesNotExist, ValueError):
            return None
        return usuario if self.user_can_authenticate(usuario) else None
