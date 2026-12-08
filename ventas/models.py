"""Modelos del sistema de ventas de Parque Safari.

Cada modelo corresponde a una tabla (db_table) del modelo relacional documentado
en el informe. Los dinero se guardan como enteros en pesos chilenos (sin decimales).
"""
import uuid

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class RolUsuario(models.TextChoices):
    ADMIN = "ADMIN", "Administrador"
    CAJERO = "CAJERO", "Cajero"
    MESERO = "MESERO", "Mesero"
    CHEF = "CHEF", "Chef"


class UsuarioManager(BaseUserManager):
    def crear(self, nombre_usuario, nombre, rol, clave):
        if not nombre_usuario:
            raise ValueError("El nombre de usuario es obligatorio.")
        usuario = self.model(nombre_usuario=nombre_usuario, nombre=nombre, rol=rol)
        usuario.set_password(clave)  # guarda un hash, nunca la clave en texto
        usuario.save(using=self._db)
        return usuario

    def create_user(self, nombre_usuario, clave=None, **extra):
        return self.crear(nombre_usuario, extra.get("nombre", nombre_usuario), extra.get("rol", RolUsuario.CAJERO), clave)


class Usuario(AbstractBaseUser):
    usuario_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nombre = models.CharField(max_length=120)
    nombre_usuario = models.CharField(max_length=80, unique=True)
    rol = models.CharField(max_length=10, choices=RolUsuario.choices)
    activo = models.BooleanField(default=True)
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    creado_en = models.DateTimeField(default=timezone.now)
    desactivado_en = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "nombre_usuario"
    REQUIRED_FIELDS = ["nombre"]
    objects = UsuarioManager()

    class Meta:
        db_table = "usuario"
        ordering = ["nombre"]
        constraints = [
            models.CheckConstraint(condition=Q(rol__in=["ADMIN", "CAJERO", "MESERO", "CHEF"]), name="usuario_rol_valido"),
        ]

    @property
    def is_active(self):  # Django consulta este atributo para permitir el ingreso
        return self.activo

    def __str__(self):
        return "%s (%s)" % (self.nombre, self.get_rol_display())


class PuntoVenta(models.Model):
    punto_venta_id = models.BigAutoField(primary_key=True)
    nombre = models.CharField(max_length=100, unique=True)
    tipo = models.CharField(max_length=40)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "punto_venta"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    CATEGORIAS = [("Preparados", "Preparados"), ("Productos terminados", "Productos terminados"), ("Juegos", "Juegos")]
    producto_id = models.BigAutoField(primary_key=True)
    nombre = models.CharField(max_length=120)
    categoria = models.CharField(max_length=40, choices=CATEGORIAS)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "producto"
        ordering = ["categoria", "nombre"]

    def __str__(self):
        return self.nombre


class MenuPuntoVenta(models.Model):
    menu_id = models.BigAutoField(primary_key=True)
    punto_venta = models.ForeignKey(PuntoVenta, on_delete=models.PROTECT, related_name="menu")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="en_menus")
    precio_actual = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    disponible = models.BooleanField(default=True)

    class Meta:
        db_table = "menu_punto_venta"
        constraints = [models.UniqueConstraint(fields=["punto_venta", "producto"], name="menu_unico_por_punto_y_producto")]
        indexes = [models.Index(fields=["punto_venta", "disponible"], name="menu_punto_disponible_idx")]


class Jornada(models.Model):
    jornada_id = models.BigAutoField(primary_key=True)
    fecha_operativa = models.DateField(unique=True)
    estado = models.CharField(max_length=10, default="ABIERTA")
    abierta_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="jornadas_abiertas")
    abierta_en = models.DateTimeField(default=timezone.now)
    cerrada_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.PROTECT, related_name="jornadas_cerradas")
    cerrada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "jornada"
        constraints = [
            # Solo puede existir una jornada ABIERTA a la vez (apertura única).
            models.UniqueConstraint(fields=["estado"], condition=Q(estado="ABIERTA"), name="una_jornada_abierta"),
            models.CheckConstraint(condition=Q(estado__in=["ABIERTA", "CERRADA"]), name="jornada_estado_valido"),
        ]


class Caja(models.Model):
    caja_id = models.BigAutoField(primary_key=True)
    jornada = models.ForeignKey(Jornada, on_delete=models.PROTECT, related_name="cajas")
    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="cajas")
    punto_venta = models.ForeignKey(PuntoVenta, on_delete=models.PROTECT, related_name="cajas")
    estado = models.CharField(max_length=10, default="ABIERTA")
    fondo_inicial = models.PositiveIntegerField(default=0)
    abierta_en = models.DateTimeField(default=timezone.now)
    cerrada_en = models.DateTimeField(null=True, blank=True)
    efectivo_contado = models.PositiveIntegerField(null=True, blank=True)
    diferencia = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "caja"
        constraints = [
            models.UniqueConstraint(fields=["jornada", "usuario"], name="una_caja_por_cajero_y_jornada"),
            models.CheckConstraint(condition=Q(estado__in=["ABIERTA", "CERRADA"]), name="caja_estado_valido"),
        ]


class Mesa(models.Model):
    mesa_id = models.BigAutoField(primary_key=True)
    punto_venta = models.ForeignKey(PuntoVenta, on_delete=models.PROTECT, related_name="mesas")
    codigo = models.CharField(max_length=12)
    habilitada = models.BooleanField(default=True)

    class Meta:
        db_table = "mesa"
        ordering = ["codigo"]
        constraints = [models.UniqueConstraint(fields=["punto_venta", "codigo"], name="mesa_codigo_unico_por_punto")]

    def __str__(self):
        return self.codigo


class Venta(models.Model):
    MODALIDADES = [("RAPIDA", "Venta rápida"), ("MESA", "Mesa")]
    venta_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    folio = models.PositiveBigIntegerField(unique=True)
    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, related_name="ventas")
    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="ventas")
    punto_venta = models.ForeignKey(PuntoVenta, on_delete=models.PROTECT, related_name="ventas")
    estado = models.CharField(max_length=12, default="CONFIRMADA")
    modalidad = models.CharField(max_length=10, choices=MODALIDADES, default="RAPIDA")
    total = models.PositiveIntegerField()
    consumo_trabajador = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.PROTECT, related_name="consumos_internos")
    creada_en = models.DateTimeField(default=timezone.now)
    anulada_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.PROTECT, related_name="ventas_anuladas")
    motivo_anulacion = models.CharField(max_length=250, blank=True, default="")

    class Meta:
        db_table = "venta"
        ordering = ["-creada_en"]
        indexes = [
            models.Index(fields=["creada_en"], name="venta_fecha_idx"),
            models.Index(fields=["caja", "estado"], name="venta_caja_estado_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(estado__in=["CONFIRMADA", "ANULADA"]), name="venta_estado_valido"),
            models.CheckConstraint(condition=Q(modalidad__in=["RAPIDA", "MESA"]), name="venta_modalidad_valida"),
        ]


class DetalleVenta(models.Model):
    detalle_id = models.BigAutoField(primary_key=True)
    venta = models.ForeignKey(Venta, on_delete=models.PROTECT, related_name="detalles")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="detalles")
    cantidad = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    precio_normal = models.PositiveIntegerField()
    precio_aplicado = models.PositiveIntegerField()
    motivo_ajuste = models.CharField(max_length=250, blank=True, default="")
    autorizado_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.PROTECT, related_name="precios_autorizados")

    class Meta:
        db_table = "detalle_venta"
        indexes = [models.Index(fields=["producto"], name="detalle_producto_idx")]

    @property
    def subtotal(self):
        return self.cantidad * self.precio_aplicado


class Pago(models.Model):
    MEDIOS = [("EFECTIVO", "Efectivo"), ("TARJETA", "Tarjeta"), ("CONSUMO_INTERNO", "Consumo interno")]
    pago_id = models.BigAutoField(primary_key=True)
    venta = models.ForeignKey(Venta, on_delete=models.PROTECT, related_name="pagos")
    medio = models.CharField(max_length=20, choices=MEDIOS)
    monto = models.PositiveIntegerField()
    recibido_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pago"
        constraints = [models.CheckConstraint(condition=Q(medio__in=["EFECTIVO", "TARJETA", "CONSUMO_INTERNO"]), name="pago_medio_valido")]


class Pedido(models.Model):
    pedido_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    venta = models.OneToOneField(Venta, on_delete=models.PROTECT, related_name="pedido")
    mesa = models.ForeignKey(Mesa, null=True, blank=True, on_delete=models.PROTECT, related_name="pedidos")
    estado = models.CharField(max_length=20, default="RECIBIDO")
    recibido_en = models.DateTimeField(default=timezone.now)
    listo_en = models.DateTimeField(null=True, blank=True)
    entregado_en = models.DateTimeField(null=True, blank=True)
    entregado_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.PROTECT, related_name="entregas")

    class Meta:
        db_table = "pedido"
        ordering = ["recibido_en"]
        indexes = [models.Index(fields=["estado", "recibido_en"], name="pedido_estado_fecha_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(estado__in=["RECIBIDO", "EN_PREPARACION", "LISTO", "ENTREGADO", "CANCELADO"]), name="pedido_estado_valido"),
        ]


class DetallePedido(models.Model):
    detalle_pedido_id = models.BigAutoField(primary_key=True)
    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="detalles")
    detalle_venta = models.OneToOneField(DetalleVenta, on_delete=models.PROTECT, related_name="detalle_pedido")
    estacion = models.CharField(max_length=10)
    comentario_preparacion = models.CharField(max_length=250, blank=True, default="")

    class Meta:
        db_table = "detalle_pedido"
        constraints = [models.CheckConstraint(condition=Q(estacion__in=["COCINA", "BARRA", "JUEGOS"]), name="detalle_pedido_estacion_valida")]


class AsignacionMesa(models.Model):
    asignacion_id = models.BigAutoField(primary_key=True)
    mesa = models.ForeignKey(Mesa, on_delete=models.PROTECT, related_name="asignaciones")
    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="asignaciones")
    asignada_en = models.DateTimeField(default=timezone.now)
    liberada_en = models.DateTimeField(null=True, blank=True)
    asignada_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="asignaciones_mesa")

    class Meta:
        db_table = "asignacion_mesa"
        constraints = [
            # Una mesa no puede tener dos ocupaciones activas al mismo tiempo.
            models.UniqueConstraint(fields=["mesa"], condition=Q(liberada_en__isnull=True), name="una_ocupacion_activa_por_mesa"),
        ]


class Auditoria(models.Model):
    auditoria_id = models.BigAutoField(primary_key=True)
    usuario = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.PROTECT, related_name="auditorias")
    accion = models.CharField(max_length=80)
    entidad = models.CharField(max_length=80)
    entidad_id = models.CharField(max_length=100)
    motivo = models.CharField(max_length=250, blank=True, default="")
    datos_cambio = models.JSONField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    registrada_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "auditoria"
        ordering = ["-registrada_en"]
        indexes = [models.Index(fields=["entidad", "entidad_id", "registrada_en"], name="auditoria_entidad_fecha_idx")]
