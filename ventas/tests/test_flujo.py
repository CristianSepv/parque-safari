"""Pruebas de integración de los procesos de negocio (vistas + base de datos)."""
from django.utils import timezone

from ventas.models import AsignacionMesa, Auditoria, Caja, DetalleVenta, Jornada, Pedido, Venta
from .base import BaseSafari, CLAVE


class PruebasJornadaYCaja(BaseSafari):
    def test_solo_existe_una_jornada_abierta(self):
        self.entrar(self.cajero)
        self.client.post("/jornada/abrir/")
        self.client.post("/jornada/abrir/")
        self.assertEqual(Jornada.objects.filter(estado="ABIERTA").count(), 1)

    def test_no_se_puede_abrir_caja_sin_jornada(self):
        self.entrar(self.cajero)
        self.client.post("/caja/abrir/", {"punto_venta": self.punto.pk, "fondo_inicial": 10000})
        self.assertEqual(Caja.objects.count(), 0)

    def test_cada_cajero_tiene_su_propia_caja(self):
        self.abrir_jornada_y_caja(self.cajero)
        self.client.logout()
        self.abrir_jornada_y_caja(self.cajero2)
        self.assertEqual(Caja.objects.count(), 2)

    def test_cierre_de_caja_calcula_la_diferencia(self):
        self.abrir_jornada_y_caja()
        self.vender([{"producto": self.hamburguesa.pk, "cantidad": 2}])           # 13.000 en efectivo
        self.client.post("/caja/cerrar/", {"efectivo_contado": 22000})            # esperado 10.000 + 13.000
        caja = Caja.objects.get()
        self.assertEqual(caja.estado, "CERRADA")
        self.assertEqual(caja.diferencia, -1000)

    def test_cajero_no_puede_cerrar_la_jornada(self):
        self.abrir_jornada_y_caja()
        self.assertEqual(self.client.post("/jornada/cerrar/").status_code, 403)

    def test_no_se_cierra_la_jornada_con_cajas_abiertas(self):
        self.abrir_jornada_y_caja()
        self.client.logout()
        self.entrar(self.admin)
        self.client.post("/jornada/cerrar/")
        self.assertEqual(Jornada.objects.get().estado, "ABIERTA")


class PruebasVentas(BaseSafari):
    def setUp(self):
        self.abrir_jornada_y_caja()

    def test_venta_rapida_de_bebida_queda_lista_para_retirar(self):
        r = self.vender([{"producto": self.bebida.pk, "cantidad": 2}])
        self.assertEqual(r.status_code, 302)
        venta = Venta.objects.get()
        self.assertEqual((venta.folio, venta.total), (1, 3600))
        self.assertEqual(venta.pedido.estado, "LISTO")

    def test_folios_son_correlativos(self):
        for _ in range(3):
            self.vender([{"producto": self.bebida.pk, "cantidad": 1}])
        self.assertEqual(list(Venta.objects.order_by("folio").values_list("folio", flat=True)), [1, 2, 3])

    def test_venta_con_mesa_ocupa_la_mesa(self):
        self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1}], modalidad="MESA", mesa=self.mesa1.pk)
        self.assertEqual(Venta.objects.get().pedido.estado, "RECIBIDO")
        self.assertTrue(AsignacionMesa.objects.filter(mesa=self.mesa1, liberada_en__isnull=True).exists())

    def test_no_se_puede_vender_en_una_mesa_ocupada(self):
        self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1}], modalidad="MESA", mesa=self.mesa1.pk)
        r = self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1}], modalidad="MESA", mesa=self.mesa1.pk)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Venta.objects.count(), 1)  # la segunda venta se deshizo completa

    def test_producto_de_otro_punto_de_venta_se_rechaza(self):
        self.assertEqual(self.vender([{"producto": self.peluche.pk, "cantidad": 1}]).status_code, 400)

    def test_comentario_llega_al_ticket_de_cocina(self):
        self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1, "comentario": "sin mayonesa"}])
        detalle = DetalleVenta.objects.get().detalle_pedido
        self.assertEqual((detalle.estacion, detalle.comentario_preparacion), ("COCINA", "sin mayonesa"))

    def test_ticket_de_juegos_no_deja_nada_pendiente(self):
        self.vender([{"producto": self.ticket.pk, "cantidad": 2}])
        self.assertEqual(Venta.objects.get().pedido.estado, "ENTREGADO")

    def test_precio_especial_sin_autorizacion_se_rechaza(self):
        r = self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1, "precio_especial": 5000, "motivo": "Convenio"}])
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Venta.objects.count(), 0)

    def test_precio_especial_con_clave_de_cajero_se_rechaza(self):
        r = self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1, "precio_especial": 5000, "motivo": "Convenio"}],
                        autoriza_usuario="cajero2", autoriza_clave=CLAVE)
        self.assertEqual(r.status_code, 400)

    def test_precio_especial_autorizado_por_admin_queda_registrado(self):
        r = self.vender([{"producto": self.hamburguesa.pk, "cantidad": 2, "precio_especial": 5000, "motivo": "Convenio empresa"}],
                        autoriza_usuario="admin", autoriza_clave=CLAVE)
        self.assertEqual(r.status_code, 302)
        d = DetalleVenta.objects.get()
        self.assertEqual((d.precio_normal, d.precio_aplicado, d.autorizado_por), (6500, 5000, self.admin))
        self.assertEqual(Venta.objects.get().total, 10000)
        self.assertTrue(Auditoria.objects.filter(accion="PRECIO_ESPECIAL").exists())

    def test_precio_especial_exige_motivo(self):
        r = self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1, "precio_especial": 5000, "motivo": ""}],
                        autoriza_usuario="admin", autoriza_clave=CLAVE)
        self.assertEqual(r.status_code, 400)

    def test_consumo_interno_exige_trabajador(self):
        self.assertEqual(self.vender([{"producto": self.bebida.pk, "cantidad": 1}], medio="CONSUMO_INTERNO").status_code, 400)
        r = self.vender([{"producto": self.bebida.pk, "cantidad": 1}], medio="CONSUMO_INTERNO", trabajador=str(self.chef.pk))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Venta.objects.get().consumo_trabajador, self.chef)

    def test_venta_sin_productos_se_rechaza(self):
        self.assertEqual(self.vender([]).status_code, 400)

    def test_anular_venta_libera_mesa_y_cancela_pedido(self):
        self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1}], modalidad="MESA", mesa=self.mesa1.pk)
        venta = Venta.objects.get()
        self.client.logout()
        self.entrar(self.admin)
        self.client.post("/venta/%s/anular/" % venta.pk, {"motivo": "Error del cajero"})
        venta.refresh_from_db()
        self.assertEqual(venta.estado, "ANULADA")
        self.assertEqual(Pedido.objects.get().estado, "CANCELADO")
        self.assertFalse(AsignacionMesa.objects.filter(liberada_en__isnull=True).exists())

    def test_cajero_no_puede_anular(self):
        self.vender([{"producto": self.bebida.pk, "cantidad": 1}])
        venta = Venta.objects.get()
        self.assertEqual(self.client.post("/venta/%s/anular/" % venta.pk, {"motivo": "Quiero anularla"}).status_code, 403)

    def test_anular_exige_motivo(self):
        self.vender([{"producto": self.bebida.pk, "cantidad": 1}])
        venta = Venta.objects.get()
        self.client.logout()
        self.entrar(self.admin)
        self.client.post("/venta/%s/anular/" % venta.pk, {"motivo": ""})
        venta.refresh_from_db()
        self.assertEqual(venta.estado, "CONFIRMADA")


class PruebasPedidosYMesas(BaseSafari):
    def setUp(self):
        self.abrir_jornada_y_caja()
        self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1}], modalidad="MESA", mesa=self.mesa1.pk)
        self.pedido = Pedido.objects.get()
        self.client.logout()

    def test_flujo_completo_del_pedido(self):
        self.entrar(self.chef)
        self.client.post("/pedidos/%s/preparar/" % self.pedido.pk)
        self.client.post("/pedidos/%s/listo/" % self.pedido.pk)
        self.client.logout()
        self.entrar(self.mesero)
        self.client.post("/pedidos/%s/entregar/" % self.pedido.pk)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, "ENTREGADO")
        self.assertIsNotNone(self.pedido.entregado_en)
        self.assertEqual(self.pedido.entregado_por, self.mesero)

    def test_no_se_puede_entregar_un_pedido_sin_prepararlo(self):
        self.entrar(self.mesero)
        self.client.post("/pedidos/%s/entregar/" % self.pedido.pk)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, "RECIBIDO")

    def test_mesero_no_puede_preparar(self):
        self.entrar(self.mesero)
        self.assertEqual(self.client.post("/pedidos/%s/preparar/" % self.pedido.pk).status_code, 403)

    def test_chef_no_puede_entregar(self):
        self.entrar(self.chef)
        self.assertEqual(self.client.post("/pedidos/%s/entregar/" % self.pedido.pk).status_code, 403)

    def test_accion_desconocida_da_404(self):
        self.entrar(self.chef)
        self.assertEqual(self.client.post("/pedidos/%s/borrar/" % self.pedido.pk).status_code, 404)

    def test_reasignar_mesa(self):
        self.entrar(self.mesero)
        self.client.post("/mesas/%d/reasignar/" % self.mesa1.pk, {"destino": self.mesa2.pk})
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.mesa, self.mesa2)
        self.assertFalse(AsignacionMesa.objects.filter(mesa=self.mesa1, liberada_en__isnull=True).exists())
        self.assertTrue(AsignacionMesa.objects.filter(mesa=self.mesa2, liberada_en__isnull=True).exists())

    def test_no_se_deshabilita_una_mesa_ocupada(self):
        self.entrar(self.admin)
        self.client.post("/mesas/%d/alternar/" % self.mesa1.pk)
        self.mesa1.refresh_from_db()
        self.assertTrue(self.mesa1.habilitada)

    def test_liberar_mesa_registra_el_tiempo(self):
        self.entrar(self.mesero)
        self.client.post("/mesas/%d/liberar/" % self.mesa1.pk)
        self.assertIsNotNone(AsignacionMesa.objects.get().liberada_en)


class PruebasReportes(BaseSafari):
    def test_reporte_suma_solo_ventas_confirmadas(self):
        self.abrir_jornada_y_caja()
        self.vender([{"producto": self.bebida.pk, "cantidad": 1}])
        self.vender([{"producto": self.bebida.pk, "cantidad": 2}])
        anulada = Venta.objects.get(folio=2)
        anulada.estado = "ANULADA"
        anulada.save()
        self.client.logout()
        self.entrar(self.admin)
        r = self.client.get("/reportes/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["total"], 1800)
        self.assertEqual(r.context["cantidad"], 1)
