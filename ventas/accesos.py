"""Control de acceso por rol y registro de auditoría."""
import functools

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import Auditoria
from .permisos import tiene_permiso


def ip_de(request):
    return request.META.get("REMOTE_ADDR")


def auditar(request, accion, entidad, entidad_id, motivo="", datos=None, usuario=None):
    # Si no se indica el usuario, se toma de la petición (puede no tenerlo, p. ej. en el ingreso).
    if usuario is None:
        actual = getattr(request, "user", None)
        usuario = actual if actual is not None and actual.is_authenticated else None
    Auditoria.objects.create(usuario=usuario, accion=accion, entidad=entidad, entidad_id=str(entidad_id),
                             motivo=motivo[:250], datos_cambio=datos, ip=ip_de(request))


def permiso_requerido(permiso):
    """Decorador para vistas de función: exige sesión iniciada y el permiso indicado."""
    def decorador(vista):
        @functools.wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not tiene_permiso(request.user.rol, permiso):
                auditar(request, "ACCESO_DENEGADO", "permiso", permiso, datos={"ruta": request.path})
                raise PermissionDenied
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


class PermisoMixin(LoginRequiredMixin):
    """Mixin para vistas basadas en clases."""
    permiso = None

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not tiene_permiso(request.user.rol, self.permiso):
            auditar(request, "ACCESO_DENEGADO", "permiso", self.permiso, datos={"ruta": request.path})
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
