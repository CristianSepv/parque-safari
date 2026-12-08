"""Pruebas de seguridad: autenticación, autorización y protección contra ataques comunes."""
from django.conf import settings
from django.test import Client

from ventas.models import Auditoria, Producto, Venta
from .base import BaseSafari, CLAVE


class PruebasAutenticacion(BaseSafari):
    def test_login_correcto_redirige_al_inicio(self):
        r = self.client.post("/ingresar/", {"username": "cajero1", "password": CLAVE})
        self.assertRedirects(r, "/")

    def test_login_incorrecto_no_inicia_sesion(self):
        self.client.post("/ingresar/", {"username": "cajero1", "password": "mala-clave-1"})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_bloqueo_tras_cinco_intentos_aunque_la_clave_sea_correcta(self):
        for _ in range(5):
            self.client.post("/ingresar/", {"username": "cajero1", "password": "mala-clave-1"})
        self.client.post("/ingresar/", {"username": "cajero1", "password": CLAVE})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_fallido_queda_en_auditoria(self):
        self.client.post("/ingresar/", {"username": "cajero1", "password": "mala-clave-1"})
        self.assertTrue(Auditoria.objects.filter(accion="LOGIN_FALLIDO", entidad_id="cajero1").exists())

    def test_clave_se_guarda_como_hash(self):
        self.assertNotEqual(self.cajero.password, CLAVE)
        self.assertTrue(self.cajero.password.startswith("pbkdf2_"))

    def test_usuario_desactivado_no_puede_entrar(self):
        self.cajero.activo = False
        self.cajero.save()
        self.client.post("/ingresar/", {"username": "cajero1", "password": CLAVE})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_sesion_expira_a_los_30_minutos(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 1800)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)

    def test_csrf_bloquea_formulario_sin_token(self):
        c = Client(enforce_csrf_checks=True)
        r = c.post("/ingresar/", {"username": "cajero1", "password": CLAVE})
        self.assertEqual(r.status_code, 403)


class PruebasAutorizacion(BaseSafari):
    def test_pagina_protegida_redirige_al_login(self):
        r = self.client.get("/ventas/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/ingresar/", r["Location"])

    def test_cajero_no_accede_a_usuarios(self):
        self.entrar(self.cajero)
        self.assertEqual(self.client.get("/usuarios/").status_code, 403)

    def test_admin_si_accede_a_usuarios(self):
        self.entrar(self.admin)
        self.assertEqual(self.client.get("/usuarios/").status_code, 200)

    def test_chef_no_puede_vender(self):
        self.entrar(self.chef)
        self.assertEqual(self.client.get("/venta/nueva/").status_code, 403)

    def test_mesero_no_ve_reportes_ni_auditoria(self):
        self.entrar(self.mesero)
        self.assertEqual(self.client.get("/reportes/").status_code, 403)
        self.assertEqual(self.client.get("/auditoria/").status_code, 403)

    def test_acceso_denegado_queda_registrado(self):
        self.entrar(self.cajero)
        self.client.get("/usuarios/")
        self.assertTrue(Auditoria.objects.filter(accion="ACCESO_DENEGADO", usuario=self.cajero).exists())

    def test_cajero_no_ve_ticket_de_otro_cajero(self):
        self.abrir_jornada_y_caja(self.cajero)
        self.vender([{"producto": self.bebida.pk, "cantidad": 1}])
        venta = Venta.objects.get()
        self.client.logout()
        self.abrir_jornada_y_caja(self.cajero2)
        self.assertEqual(self.client.get("/venta/%s/ticket/" % venta.pk).status_code, 404)


class PruebasProteccionContraAtaques(BaseSafari):
    def test_cabeceras_de_seguridad_presentes(self):
        r = self.client.get("/ingresar/")
        self.assertIn("default-src 'self'", r["Content-Security-Policy"])
        self.assertEqual(r["X-Frame-Options"], "DENY")

    def test_comentario_con_script_se_muestra_escapado(self):
        self.abrir_jornada_y_caja()
        malo = "<script>alert(1)</script>"
        r = self.vender([{"producto": self.hamburguesa.pk, "cantidad": 1, "comentario": malo}])
        self.assertEqual(r.status_code, 302)
        ticket = self.client.get(r["Location"])
        self.assertNotContains(ticket, malo)
        self.assertContains(ticket, "&lt;script&gt;")

    def test_inyeccion_sql_en_filtro_de_auditoria_no_rompe_nada(self):
        self.entrar(self.admin)
        r = self.client.get("/auditoria/", {"accion": "'; DROP TABLE producto; --"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(Producto.objects.exists())

    def test_cliente_no_puede_imponer_el_precio(self):
        self.abrir_jornada_y_caja()
        self.vender([{"producto": self.bebida.pk, "cantidad": 1, "precio": 1}])
        self.assertEqual(Venta.objects.get().total, 1800)  # se usó el precio del menú, no el enviado

    def test_carrito_con_json_invalido_se_rechaza(self):
        self.abrir_jornada_y_caja()
        r = self.client.post("/venta/nueva/", {"carrito": "{no es json", "modalidad": "RAPIDA", "medio": "EFECTIVO"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Venta.objects.count(), 0)

    def test_cantidad_fuera_de_rango_se_rechaza(self):
        self.abrir_jornada_y_caja()
        self.assertEqual(self.vender([{"producto": self.bebida.pk, "cantidad": 1000}]).status_code, 400)
        self.assertEqual(self.vender([{"producto": self.bebida.pk, "cantidad": -3}]).status_code, 400)

    def test_ids_mal_formados_no_provocan_error_500(self):
        self.abrir_jornada_y_caja()
        self.assertEqual(self.vender([{"producto": self.bebida.pk, "cantidad": 1}], modalidad="MESA", mesa="abc").status_code, 400)
        self.assertEqual(self.vender([{"producto": self.bebida.pk, "cantidad": 1}], medio="CONSUMO_INTERNO", trabajador="xyz").status_code, 400)
