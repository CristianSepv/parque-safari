import json

from django.test import TestCase
from django.utils import timezone

from ventas.models import Jornada, MenuPuntoVenta, Mesa, Producto, PuntoVenta, Usuario

CLAVE = "Prueba2026ok"


class BaseSafari(TestCase):
    """Prepara un parque de prueba pequeño: 4 usuarios, un restaurante, 3 productos y 2 mesas."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.crear("admin", "Admin", "ADMIN", CLAVE)
        cls.cajero = Usuario.objects.crear("cajero1", "Cajero Uno", "CAJERO", CLAVE)
        cls.cajero2 = Usuario.objects.crear("cajero2", "Cajero Dos", "CAJERO", CLAVE)
        cls.mesero = Usuario.objects.crear("mesero1", "Mesero Uno", "MESERO", CLAVE)
        cls.chef = Usuario.objects.crear("chef1", "Chef Uno", "CHEF", CLAVE)
        cls.punto = PuntoVenta.objects.create(nombre="Restaurante", tipo="Comida")
        cls.otro_punto = PuntoVenta.objects.create(nombre="Peluches", tipo="Souvenir")
        cls.hamburguesa = Producto.objects.create(nombre="Hamburguesa", categoria="Preparados")
        cls.bebida = Producto.objects.create(nombre="Bebida", categoria="Productos terminados")
        cls.ticket = Producto.objects.create(nombre="Ticket tirolesa", categoria="Juegos")
        cls.peluche = Producto.objects.create(nombre="Peluche", categoria="Productos terminados")
        for prod, precio in ((cls.hamburguesa, 6500), (cls.bebida, 1800), (cls.ticket, 9900)):
            MenuPuntoVenta.objects.create(punto_venta=cls.punto, producto=prod, precio_actual=precio)
        MenuPuntoVenta.objects.create(punto_venta=cls.otro_punto, producto=cls.peluche, precio_actual=12000)
        cls.mesa1 = Mesa.objects.create(punto_venta=cls.punto, codigo="A1")
        cls.mesa2 = Mesa.objects.create(punto_venta=cls.punto, codigo="A2")

    def entrar(self, usuario):
        self.assertTrue(self.client.login(username=usuario.nombre_usuario, password=CLAVE))

    def abrir_jornada_y_caja(self, cajero=None):
        cajero = cajero or self.cajero
        if not Jornada.objects.filter(estado="ABIERTA").exists():
            Jornada.objects.create(fecha_operativa=timezone.localdate(), abierta_por=cajero)
        self.entrar(cajero)
        self.client.post("/caja/abrir/", {"punto_venta": self.punto.pk, "fondo_inicial": 10000})

    def vender(self, items, **extra):
        datos = {"carrito": json.dumps(items), "modalidad": "RAPIDA", "medio": "EFECTIVO"}
        datos.update(extra)
        return self.client.post("/venta/nueva/", datos)
