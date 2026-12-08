"""Matriz de permisos por rol (política de autorización).

Principio de privilegio mínimo: cada rol recibe solo lo que necesita.
"""
ADMIN, CAJERO, MESERO, CHEF = "ADMIN", "CAJERO", "MESERO", "CHEF"

PERMISOS = {
    "usuarios.gestionar": {ADMIN},
    "puntos_venta.gestionar": {ADMIN},
    "puntos_venta.ver": {ADMIN, CAJERO},
    "productos.gestionar": {ADMIN},
    "jornada.abrir": {ADMIN, CAJERO},
    "jornada.cerrar": {ADMIN},
    "caja.operar": {CAJERO},
    "venta.crear": {CAJERO},
    "venta.autorizar_precio": {ADMIN},
    "venta.ver": {ADMIN, CAJERO},
    "venta.anular": {ADMIN},
    "pedido.ver": {ADMIN, CAJERO, MESERO, CHEF},
    "pedido.preparar": {CHEF},
    "pedido.entregar": {CAJERO, MESERO},
    "mesa.gestionar": {ADMIN},
    "mesa.operar": {CAJERO, MESERO},
    "consumo.reporte": {ADMIN},
    "reportes.ver": {ADMIN},
    "auditoria.ver": {ADMIN},
}


def tiene_permiso(rol, permiso):
    return rol in PERMISOS.get(permiso, set())
