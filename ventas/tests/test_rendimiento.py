"""Pruebas de rendimiento sencillas: tiempos con muchas ventas. Los tiempos quedan impresos en pantalla."""
import time

from ventas.models import Venta
from .base import BaseSafari


class PruebasRendimiento(BaseSafari):
    CANTIDAD = 150

    def test_registrar_muchas_ventas_seguidas(self):
        self.abrir_jornada_y_caja()
        inicio = time.perf_counter()
        for _ in range(self.CANTIDAD):
            r = self.vender([{"producto": self.bebida.pk, "cantidad": 1}, {"producto": self.ticket.pk, "cantidad": 1}])
            self.assertEqual(r.status_code, 302)
        total = time.perf_counter() - inicio
        promedio = total / self.CANTIDAD
        print("\n[RENDIMIENTO] %d ventas en %.2f s -> %.0f ms por venta" % (self.CANTIDAD, total, promedio * 1000))
        self.assertEqual(Venta.objects.count(), self.CANTIDAD)
        self.assertLess(promedio, 0.5)  # meta del proyecto: menos de 0,5 s por venta en el servidor

    def test_reporte_con_muchas_ventas_carga_rapido(self):
        self.abrir_jornada_y_caja()
        for _ in range(self.CANTIDAD):
            self.vender([{"producto": self.bebida.pk, "cantidad": 1}])
        self.client.logout()
        self.entrar(self.admin)
        inicio = time.perf_counter()
        r = self.client.get("/reportes/")
        duracion = time.perf_counter() - inicio
        print("\n[RENDIMIENTO] Reporte con %d ventas cargó en %.0f ms" % (self.CANTIDAD, duracion * 1000))
        self.assertEqual(r.status_code, 200)
        self.assertLess(duracion, 2.0)
