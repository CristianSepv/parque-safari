"""Carga datos de demostración (usuarios, puntos de venta, productos, menús y mesas).

Uso:  python manage.py cargar_datos_demo
La contraseña de los usuarios de prueba se toma de la variable DEMO_CLAVE (o se pide en pantalla).
"""
import getpass
import os

from django.core.management.base import BaseCommand
from django.db import transaction

from ventas.models import MenuPuntoVenta, Mesa, Producto, PuntoVenta, Usuario

USUARIOS = [("admin", "Administrador Safari", "ADMIN"), ("cajero1", "Cajero Uno", "CAJERO"),
            ("cajero2", "Cajero Dos", "CAJERO"), ("mesero1", "Mesero Uno", "MESERO"), ("chef1", "Chef Uno", "CHEF")]
PUNTOS = [("Restaurante", "Comida"), ("Heladería", "Helados"), ("Peluches (Souvenir)", "Souvenir"), ("Tickets Varios", "Juegos")]
PRODUCTOS = [  # nombre, categoría, {punto: precio}
    ("Hamburguesa clásica", "Preparados", {"Restaurante": 6500}),
    ("Completo italiano", "Preparados", {"Restaurante": 3500}),
    ("Pollo con arroz", "Preparados", {"Restaurante": 7200}),
    ("Papas fritas", "Preparados", {"Restaurante": 3000}),
    ("Bebida lata 350 cc", "Productos terminados", {"Restaurante": 1800, "Heladería": 1800}),
    ("Agua mineral", "Productos terminados", {"Restaurante": 1500, "Heladería": 1500}),
    ("Helado de palito", "Productos terminados", {"Heladería": 1500}),
    ("Helado en copa", "Productos terminados", {"Heladería": 3200}),
    ("Peluche león", "Productos terminados", {"Peluches (Souvenir)": 12900}),
    ("Peluche jirafa", "Productos terminados", {"Peluches (Souvenir)": 11900}),
    ("Ticket tirolesa", "Juegos", {"Tickets Varios": 9900}),
    ("Ticket safari en bus", "Juegos", {"Tickets Varios": 6900}),
]


class Command(BaseCommand):
    help = "Crea datos de demostración para probar el sistema."

    @transaction.atomic
    def handle(self, *args, **opciones):
        clave = os.environ.get("DEMO_CLAVE") or getpass.getpass("Contraseña para los usuarios de prueba (mín. 10, letras y números): ")
        for nombre_usuario, nombre, rol in USUARIOS:
            u, creado = Usuario.objects.get_or_create(nombre_usuario=nombre_usuario, defaults={"nombre": nombre, "rol": rol})
            if creado:
                u.set_password(clave)
                u.save()
        puntos = {n: PuntoVenta.objects.get_or_create(nombre=n, defaults={"tipo": t})[0] for n, t in PUNTOS}
        for nombre, categoria, precios in PRODUCTOS:
            p, _ = Producto.objects.get_or_create(nombre=nombre, defaults={"categoria": categoria})
            for punto, precio in precios.items():
                MenuPuntoVenta.objects.get_or_create(punto_venta=puntos[punto], producto=p, defaults={"precio_actual": precio})
        for serie in "ABCDEFGH":
            for n in range(1, 8):
                Mesa.objects.get_or_create(punto_venta=puntos["Restaurante"], codigo="%s%d" % (serie, n),
                                           defaults={"habilitada": serie in "ABCDE"})
        self.stdout.write(self.style.SUCCESS("Datos de demostración cargados (usuarios: admin, cajero1, cajero2, mesero1, chef1)."))
