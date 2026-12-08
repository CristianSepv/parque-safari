"""Crea el primer administrador del sistema (para el servidor real)."""
import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from ventas import reglas
from ventas.models import Usuario


class Command(BaseCommand):
    help = "Crea un usuario administrador pidiendo la contraseña por pantalla."

    def add_arguments(self, parser):
        parser.add_argument("nombre_usuario")
        parser.add_argument("--nombre", default="Administrador")

    def handle(self, *args, nombre_usuario, nombre, **opciones):
        if Usuario.objects.filter(nombre_usuario=nombre_usuario).exists():
            raise CommandError("Ese usuario ya existe.")
        clave = getpass.getpass("Contraseña: ")
        if clave != getpass.getpass("Repite la contraseña: "):
            raise CommandError("Las contraseñas no coinciden.")
        if not reglas.clave_es_segura(clave):
            raise CommandError("La contraseña debe tener al menos 10 caracteres, con letras y números.")
        try:
            validate_password(clave)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        Usuario.objects.crear(nombre_usuario, nombre, "ADMIN", clave)
        self.stdout.write(self.style.SUCCESS("Administrador creado."))
