"""Pruebas unitarias de las reglas de negocio (no necesitan base de datos)."""
import unittest
from datetime import datetime, timedelta

from ventas import reglas, permisos


class PruebasReglas(unittest.TestCase):
    def test_total_suma_cantidad_por_precio(self):
        self.assertEqual(reglas.calcular_total([(2, 3500), (1, 1500)]), 8500)

    def test_total_rechaza_cantidad_cero(self):
        with self.assertRaises(ValueError):
            reglas.calcular_total([(0, 3500)])

    def test_total_rechaza_precio_negativo(self):
        with self.assertRaises(ValueError):
            reglas.calcular_total([(1, -10)])

    def test_caja_cuadra(self):
        self.assertEqual(reglas.diferencia_caja(10000, 25000, 35000), 0)

    def test_caja_falta_dinero(self):
        self.assertEqual(reglas.diferencia_caja(10000, 25000, 34000), -1000)

    def test_caja_sobra_dinero(self):
        self.assertEqual(reglas.diferencia_caja(10000, 25000, 36500), 1500)

    def test_caja_no_acepta_contado_negativo(self):
        with self.assertRaises(ValueError):
            reglas.diferencia_caja(10000, 0, -1)

    def test_precio_igual_al_normal_no_es_ajuste(self):
        self.assertFalse(reglas.validar_precio_especial(3500, 3500, "", None))

    def test_precio_distinto_sin_motivo_falla(self):
        with self.assertRaises(ValueError):
            reglas.validar_precio_especial(3500, 3000, "", "admin")

    def test_precio_distinto_sin_autorizacion_falla(self):
        with self.assertRaises(ValueError):
            reglas.validar_precio_especial(3500, 3000, "Convenio empresa", None)

    def test_precio_distinto_con_motivo_y_autorizacion_ok(self):
        self.assertTrue(reglas.validar_precio_especial(3500, 3000, "Convenio empresa", "admin"))

    def test_precio_cero_falla(self):
        with self.assertRaises(ValueError):
            reglas.validar_precio_especial(3500, 0, "x", "admin")

    def test_estaciones_por_categoria(self):
        self.assertEqual(reglas.estacion_para("Preparados"), "COCINA")
        self.assertEqual(reglas.estacion_para("Productos terminados"), "BARRA")
        self.assertEqual(reglas.estacion_para("Juegos"), "JUEGOS")

    def test_comentario_quita_caracteres_de_control(self):
        self.assertEqual(reglas.limpiar_comentario("sin mayo\n\x00 "), "sin mayo")

    def test_comentario_muy_largo_falla(self):
        with self.assertRaises(ValueError):
            reglas.limpiar_comentario("a" * 251)

    def test_comentario_no_interpreta_html(self):
        # La regla no elimina el HTML: lo escapa la plantilla de Django al mostrarlo.
        self.assertEqual(reglas.limpiar_comentario("<b>x</b>"), "<b>x</b>")

    def test_clave_segura(self):
        self.assertTrue(reglas.clave_es_segura("Safari2026ok"))
        self.assertFalse(reglas.clave_es_segura("corta1"))
        self.assertFalse(reglas.clave_es_segura("sololetrasmuylarga"))
        self.assertFalse(reglas.clave_es_segura("12345678901234"))

    def test_bloqueo_tras_cinco_intentos(self):
        ahora = datetime(2026, 12, 6, 10, 0)
        intentos, bloqueo = 0, None
        for _ in range(4):
            intentos, bloqueo = reglas.registrar_intento_fallido(intentos, ahora)
            self.assertIsNone(bloqueo)
        intentos, bloqueo = reglas.registrar_intento_fallido(intentos, ahora)
        self.assertEqual(bloqueo, ahora + timedelta(minutes=15))
        self.assertTrue(reglas.esta_bloqueado(bloqueo, ahora + timedelta(minutes=14)))
        self.assertFalse(reglas.esta_bloqueado(bloqueo, ahora + timedelta(minutes=16)))

    def test_transiciones_de_pedido(self):
        self.assertTrue(reglas.transicion_pedido_valida("RECIBIDO", "EN_PREPARACION"))
        self.assertTrue(reglas.transicion_pedido_valida("LISTO", "ENTREGADO"))
        self.assertFalse(reglas.transicion_pedido_valida("RECIBIDO", "ENTREGADO"))
        self.assertFalse(reglas.transicion_pedido_valida("ENTREGADO", "LISTO"))

    def test_pedido_solo_de_juegos_se_entrega_al_tiro(self):
        self.assertEqual(reglas.estado_pedido_inicial(["JUEGOS"]), "ENTREGADO")
        self.assertEqual(reglas.estado_pedido_inicial(["JUEGOS", "COCINA"]), "RECIBIDO")

    def test_pedido_sin_cocina_queda_listo(self):
        self.assertEqual(reglas.estado_pedido_inicial(["BARRA", "JUEGOS"]), "LISTO")

    def test_formato_pesos(self):
        self.assertEqual(reglas.formato_clp(1234567), "$1.234.567")


class PruebasPermisos(unittest.TestCase):
    def test_cajero_no_gestiona_usuarios(self):
        self.assertFalse(permisos.tiene_permiso("CAJERO", "usuarios.gestionar"))

    def test_solo_admin_anula_ventas(self):
        for rol in ("CAJERO", "MESERO", "CHEF"):
            self.assertFalse(permisos.tiene_permiso(rol, "venta.anular"))
        self.assertTrue(permisos.tiene_permiso("ADMIN", "venta.anular"))

    def test_chef_prepara_pero_no_vende(self):
        self.assertTrue(permisos.tiene_permiso("CHEF", "pedido.preparar"))
        self.assertFalse(permisos.tiene_permiso("CHEF", "venta.crear"))

    def test_permiso_inexistente_se_niega(self):
        self.assertFalse(permisos.tiene_permiso("ADMIN", "cosa.inventada"))


if __name__ == "__main__":
    unittest.main()
