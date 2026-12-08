from .permisos import tiene_permiso


def datos_globales(request):
    """Deja disponible en todas las plantillas qué puede hacer el usuario (para el menú)."""
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {}
    rol = usuario.rol
    return {"puede": {
        "ventas": tiene_permiso(rol, "venta.crear"),
        "caja": tiene_permiso(rol, "caja.operar"),
        "pedidos": tiene_permiso(rol, "pedido.ver"),
        "mesas": tiene_permiso(rol, "mesa.operar"),
        "historial": tiene_permiso(rol, "venta.ver"),
        "admin": tiene_permiso(rol, "usuarios.gestionar"),
        "reportes": tiene_permiso(rol, "reportes.ver"),
    }}
