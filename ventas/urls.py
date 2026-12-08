from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("ingresar/", auth_views.LoginView.as_view(template_name="ventas/login.html", redirect_authenticated_user=True), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("clave/", auth_views.PasswordChangeView.as_view(template_name="ventas/cambiar_clave.html", success_url="/"), name="cambiar_clave"),

    path("jornada/abrir/", views.jornada_abrir, name="jornada_abrir"),
    path("jornada/cerrar/", views.jornada_cerrar, name="jornada_cerrar"),
    path("caja/abrir/", views.caja_abrir, name="caja_abrir"),
    path("caja/cerrar/", views.caja_cerrar, name="caja_cerrar"),

    path("venta/nueva/", views.venta_nueva, name="venta_nueva"),
    path("venta/<uuid:venta_id>/ticket/", views.venta_ticket, name="venta_ticket"),
    path("venta/<uuid:venta_id>/anular/", views.venta_anular, name="venta_anular"),
    path("ventas/", views.ventas_lista, name="ventas_lista"),

    path("pedidos/", views.pedidos, name="pedidos"),
    path("pedidos/<uuid:pedido_id>/<str:accion>/", views.pedido_accion, name="pedido_accion"),

    path("mesas/", views.mesas, name="mesas"),
    path("mesas/nueva/", views.mesa_form, name="mesa_nueva"),
    path("mesas/<int:mesa_id>/liberar/", views.mesa_liberar, name="mesa_liberar"),
    path("mesas/<int:mesa_id>/reasignar/", views.mesa_reasignar, name="mesa_reasignar"),
    path("mesas/<int:mesa_id>/alternar/", views.mesa_alternar, name="mesa_alternar"),

    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/nuevo/", views.usuario_form, name="usuario_nuevo"),
    path("usuarios/<uuid:pk>/", views.usuario_form, name="usuario_editar"),
    path("puntos-venta/", views.puntos_venta, name="puntos_venta"),
    path("puntos-venta/nuevo/", views.punto_form, name="punto_nuevo"),
    path("puntos-venta/<int:pk>/", views.punto_form, name="punto_editar"),
    path("productos/", views.productos, name="productos"),
    path("productos/nuevo/", views.producto_form, name="producto_nuevo"),
    path("productos/<int:pk>/", views.producto_form, name="producto_editar"),
    path("menus/", views.menus, name="menus"),
    path("menus/nuevo/", views.menu_form, name="menu_nuevo"),
    path("menus/<int:pk>/", views.menu_form, name="menu_editar"),

    path("reportes/", views.reportes, name="reportes"),
    path("consumo-interno/", views.consumo_interno, name="consumo_interno"),
    path("auditoria/", views.auditoria, name="auditoria"),
]
