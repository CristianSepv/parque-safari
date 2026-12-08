"""Vistas del sistema de ventas de Parque Safari."""
import json
import uuid
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import F, IntegerField, Max, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import reglas
from .accesos import auditar, permiso_requerido
from .forms import (AbrirCajaForm, AnularForm, CerrarCajaForm, MenuForm, MesaForm, ProductoForm,
                    PuntoVentaForm, UsuarioForm)
from .models import (AsignacionMesa, Auditoria, Caja, DetallePedido, DetalleVenta, Jornada, MenuPuntoVenta,
                     Mesa, Pago, Pedido, Producto, PuntoVenta, Usuario, Venta)
from .permisos import tiene_permiso


class ErrorVenta(Exception):
    """Error de regla de negocio que se muestra al cajero (no es un fallo del sistema)."""


# ---------------------------------------------------------------- utilidades
def jornada_abierta():
    return Jornada.objects.filter(estado="ABIERTA").first()


def caja_abierta(usuario):
    jornada = jornada_abierta()
    if not jornada:
        return None
    return (Caja.objects.filter(jornada=jornada, usuario=usuario, estado="ABIERTA")
            .select_related("punto_venta").first())


def efectivo_de_ventas(caja):
    total = Pago.objects.filter(venta__caja=caja, venta__estado="CONFIRMADA", medio="EFECTIVO").aggregate(t=Sum("monto"))["t"]
    return total or 0


def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return 0


def _uuid_o_none(valor):
    try:
        return uuid.UUID(str(valor))
    except (TypeError, ValueError, AttributeError):
        return None


def _fecha_param(texto, defecto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return defecto


# ---------------------------------------------------------------- inicio
@login_required
def inicio(request):
    contexto = {"jornada": jornada_abierta(), "caja": caja_abierta(request.user)}
    if tiene_permiso(request.user.rol, "pedido.ver"):
        contexto["pedidos_activos"] = Pedido.objects.filter(estado__in=["RECIBIDO", "EN_PREPARACION", "LISTO"]).count()
    return render(request, "ventas/inicio.html", contexto)


# ---------------------------------------------------------------- jornada y caja
@require_POST
@permiso_requerido("jornada.abrir")
def jornada_abrir(request):
    if jornada_abierta():
        messages.info(request, "La jornada de hoy ya está abierta. Puedes abrir tu caja.")
        return redirect("inicio")
    try:
        with transaction.atomic():
            jornada = Jornada.objects.create(fecha_operativa=timezone.localdate(), abierta_por=request.user)
    except IntegrityError:
        messages.error(request, "Ya existe una jornada para esta fecha.")
        return redirect("inicio")
    auditar(request, "JORNADA_ABIERTA", "jornada", jornada.pk)
    messages.success(request, "Jornada abierta. Los demás cajeros se acoplan automáticamente.")
    return redirect("inicio")


@require_POST
@permiso_requerido("jornada.cerrar")
def jornada_cerrar(request):
    jornada = jornada_abierta()
    if not jornada:
        messages.info(request, "No hay una jornada abierta.")
    elif jornada.cajas.filter(estado="ABIERTA").exists():
        messages.error(request, "No se puede cerrar la jornada: aún hay cajas abiertas.")
    else:
        jornada.estado, jornada.cerrada_por, jornada.cerrada_en = "CERRADA", request.user, timezone.now()
        jornada.save()
        auditar(request, "JORNADA_CERRADA", "jornada", jornada.pk)
        messages.success(request, "Jornada cerrada.")
    return redirect("inicio")


@permiso_requerido("caja.operar")
def caja_abrir(request):
    jornada = jornada_abierta()
    if not jornada:
        messages.error(request, "Primero debe abrirse la jornada del día.")
        return redirect("inicio")
    if caja_abierta(request.user):
        return redirect("venta_nueva")
    form = AbrirCajaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                caja = Caja.objects.create(jornada=jornada, usuario=request.user,
                                           punto_venta=form.cleaned_data["punto_venta"],
                                           fondo_inicial=form.cleaned_data["fondo_inicial"])
        except IntegrityError:
            messages.error(request, "Ya tienes una caja en esta jornada (abierta o cerrada).")
            return redirect("inicio")
        auditar(request, "CAJA_ABIERTA", "caja", caja.pk, datos={"fondo_inicial": caja.fondo_inicial})
        return redirect("venta_nueva")
    return render(request, "ventas/caja_abrir.html", {"form": form})


@permiso_requerido("caja.operar")
def caja_cerrar(request):
    caja = caja_abierta(request.user)
    if not caja:
        messages.info(request, "No tienes una caja abierta.")
        return redirect("inicio")
    esperado = caja.fondo_inicial + efectivo_de_ventas(caja)
    form = CerrarCajaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        contado = form.cleaned_data["efectivo_contado"]
        with transaction.atomic():
            caja = Caja.objects.select_for_update().get(pk=caja.pk)
            caja.efectivo_contado = contado
            caja.diferencia = reglas.diferencia_caja(caja.fondo_inicial, efectivo_de_ventas(caja), contado)
            caja.estado, caja.cerrada_en = "CERRADA", timezone.now()
            caja.save()
        auditar(request, "CAJA_CERRADA", "caja", caja.pk, datos={"diferencia": caja.diferencia})
        return render(request, "ventas/caja_cerrada.html", {"caja": caja})
    return render(request, "ventas/caja_cerrar.html", {"form": form, "caja": caja, "esperado": esperado,
                                                        "ventas_efectivo": esperado - caja.fondo_inicial})


# ---------------------------------------------------------------- venta (POS)
def _mesas_libres(punto_venta):
    # Mesas habilitadas del local que no tienen una ocupación activa (sin fecha de liberación).
    ocupadas = AsignacionMesa.objects.filter(liberada_en__isnull=True).values("mesa_id")
    return (Mesa.objects.filter(punto_venta=punto_venta, habilitada=True)
            .exclude(pk__in=ocupadas).order_by("codigo"))


def _contexto_pos(caja, carrito_previo=None):
    menu = (MenuPuntoVenta.objects.filter(punto_venta=caja.punto_venta, disponible=True, producto__activo=True)
            .select_related("producto").order_by("producto__categoria", "producto__nombre"))
    categorias = {}
    for item in menu:
        categorias.setdefault(item.producto.categoria, []).append(item)
    return {"caja": caja, "categorias": categorias, "mesas": _mesas_libres(caja.punto_venta),
            "trabajadores": Usuario.objects.filter(activo=True).order_by("nombre"),
            "carrito_previo": carrito_previo or []}


@permiso_requerido("venta.crear")
def venta_nueva(request):
    caja = caja_abierta(request.user)
    if not caja:
        messages.info(request, "Abre tu caja para empezar a vender.")
        return redirect("caja_abrir")
    if request.method == "POST":
        return _confirmar_venta(request, caja)
    return render(request, "ventas/venta_nueva.html", _contexto_pos(caja))


def _leer_carrito(texto):
    try:
        datos = json.loads(texto or "[]")
    except ValueError:
        raise ErrorVenta("El carrito llegó dañado. Intenta de nuevo.")
    if not isinstance(datos, list) or not (1 <= len(datos) <= 50):
        raise ErrorVenta("Agrega al menos un producto (máximo 50 líneas).")
    return datos


def _autorizador(request):
    """Valida que quien autoriza un precio especial sea un administrador activo."""
    admin = authenticate(request, username=request.POST.get("autoriza_usuario", "").strip(),
                         password=request.POST.get("autoriza_clave", ""))
    if admin is None or not tiene_permiso(admin.rol, "venta.autorizar_precio"):
        raise ErrorVenta("La autorización del administrador no es válida.")
    return admin


def _crear_venta(request, caja, carrito):
    modalidad = request.POST.get("modalidad", "RAPIDA")
    medio = request.POST.get("medio", "EFECTIVO")
    if modalidad not in ("RAPIDA", "MESA"):
        raise ErrorVenta("Modalidad no válida.")
    if medio not in ("EFECTIVO", "TARJETA", "CONSUMO_INTERNO"):
        raise ErrorVenta("Medio de pago no válido.")

    menu = {m.producto_id: m for m in MenuPuntoVenta.objects.filter(
        punto_venta=caja.punto_venta, disponible=True, producto__activo=True).select_related("producto")}

    lineas, hay_precio_especial = [], False
    for item in carrito:
        try:
            producto_id, cantidad = int(item.get("producto")), int(item.get("cantidad"))
        except (TypeError, ValueError, AttributeError):
            raise ErrorVenta("Hay una línea del carrito con datos inválidos.")
        if producto_id not in menu:
            raise ErrorVenta("Un producto no está disponible en este punto de venta.")
        if not (1 <= cantidad <= 99):
            raise ErrorVenta("La cantidad debe estar entre 1 y 99.")
        precio_normal = menu[producto_id].precio_actual
        especial = item.get("precio_especial")
        precio = precio_normal
        if especial not in (None, "", precio_normal):
            try:
                precio = int(especial)
            except (TypeError, ValueError):
                raise ErrorVenta("Precio especial inválido.")
            hay_precio_especial = True
        try:
            comentario = reglas.limpiar_comentario(item.get("comentario", "")) if menu[producto_id].producto.categoria == "Preparados" else ""
        except ValueError as e:
            raise ErrorVenta(str(e))
        lineas.append({"menu": menu[producto_id], "cantidad": cantidad, "normal": precio_normal, "precio": precio,
                       "motivo": str(item.get("motivo", "")).strip()[:250], "comentario": comentario})

    autoriza = _autorizador(request) if hay_precio_especial else None
    for ln in lineas:
        try:
            ln["ajustado"] = reglas.validar_precio_especial(ln["normal"], ln["precio"], ln["motivo"], autoriza)
        except ValueError as e:
            raise ErrorVenta(str(e))

    try:
        total = reglas.calcular_total((ln["cantidad"], ln["precio"]) for ln in lineas)
    except ValueError as e:
        raise ErrorVenta(str(e))

    trabajador = None
    if medio == "CONSUMO_INTERNO":
        trabajador = Usuario.objects.filter(pk=_uuid_o_none(request.POST.get("trabajador")), activo=True).first()
        if trabajador is None:
            raise ErrorVenta("Selecciona al trabajador que registra el consumo interno.")

    mesa = None
    if modalidad == "MESA":
        mesa = Mesa.objects.filter(pk=_entero(request.POST.get("mesa")), punto_venta=caja.punto_venta, habilitada=True).first()
        if mesa is None:
            raise ErrorVenta("Elige una mesa habilitada para la modalidad Mesa.")

    with transaction.atomic():
        # Se bloquea la jornada para entregar folios sin repetirse aunque vendan varios cajeros a la vez.
        Jornada.objects.select_for_update().get(pk=caja.jornada_id)
        caja = Caja.objects.select_for_update().get(pk=caja.pk)
        if caja.estado != "ABIERTA":
            raise ErrorVenta("Tu caja ya está cerrada.")
        folio = (Venta.objects.aggregate(m=Max("folio"))["m"] or 0) + 1
        venta = Venta.objects.create(folio=folio, caja=caja, usuario=request.user, punto_venta=caja.punto_venta,
                                     modalidad=modalidad, total=total, consumo_trabajador=trabajador)
        Pago.objects.create(venta=venta, medio=medio, monto=total)
        estaciones = [reglas.estacion_para(ln["menu"].producto.categoria) for ln in lineas]
        estado = reglas.estado_pedido_inicial(estaciones)
        pedido = Pedido.objects.create(venta=venta, mesa=mesa, estado=estado)
        if estado in ("LISTO", "ENTREGADO"):
            pedido.listo_en = timezone.now()
        if estado == "ENTREGADO":
            pedido.entregado_en, pedido.entregado_por = timezone.now(), request.user
        if pedido.listo_en:
            pedido.save()
        for ln, estacion in zip(lineas, estaciones):
            detalle = DetalleVenta.objects.create(
                venta=venta, producto=ln["menu"].producto, cantidad=ln["cantidad"], precio_normal=ln["normal"],
                precio_aplicado=ln["precio"], motivo_ajuste=ln["motivo"] if ln["ajustado"] else "",
                autorizado_por=autoriza if ln["ajustado"] else None)
            DetallePedido.objects.create(pedido=pedido, detalle_venta=detalle, estacion=estacion,
                                         comentario_preparacion=ln["comentario"])
            if ln["ajustado"]:
                auditar(request, "PRECIO_ESPECIAL", "detalle_venta", detalle.pk, motivo=ln["motivo"],
                        datos={"normal": ln["normal"], "aplicado": ln["precio"], "autoriza": autoriza.nombre_usuario})
        if mesa:
            try:
                with transaction.atomic():
                    AsignacionMesa.objects.create(mesa=mesa, pedido=pedido, asignada_por=request.user)
            except IntegrityError:
                raise ErrorVenta("La mesa %s ya está ocupada." % mesa.codigo)
        auditar(request, "VENTA_CREADA", "venta", venta.pk, datos={"folio": folio, "total": total, "medio": medio})
    return venta


def _confirmar_venta(request, caja):
    carrito = []
    try:
        carrito = _leer_carrito(request.POST.get("carrito"))
        venta = _crear_venta(request, caja, carrito)
    except ErrorVenta as e:
        messages.error(request, str(e))
        previo = [{k: x.get(k) for k in ("producto", "cantidad", "comentario", "precio_especial", "motivo")}
                  for x in carrito if isinstance(x, dict)]
        return render(request, "ventas/venta_nueva.html", _contexto_pos(caja, previo), status=400)
    return redirect("venta_ticket", venta_id=venta.pk)


def _venta_visible(request, venta_id):
    venta = get_object_or_404(Venta.objects.select_related("caja", "usuario", "punto_venta", "pedido__mesa"), pk=venta_id)
    if request.user.rol != "ADMIN" and venta.usuario_id != request.user.pk:
        auditar(request, "ACCESO_DENEGADO", "venta", venta.pk)
        raise Http404  # no se revela que la venta existe
    return venta


@permiso_requerido("venta.ver")
def venta_ticket(request, venta_id):
    venta = _venta_visible(request, venta_id)
    detalles = list(venta.detalles.select_related("producto", "detalle_pedido"))
    tickets = {"COCINA": [], "BARRA": []}
    for d in detalles:
        est = d.detalle_pedido.estacion
        tickets["COCINA" if est == "COCINA" else "BARRA"].append(d)
    return render(request, "ventas/ticket.html", {"venta": venta, "detalles": detalles, "cocina": tickets["COCINA"],
                                                   "barra": tickets["BARRA"], "pago": venta.pagos.first()})


@permiso_requerido("venta.ver")
def ventas_lista(request):
    hoy = timezone.localdate()
    dia = _fecha_param(request.GET.get("fecha"), hoy)
    inicio_dia = timezone.make_aware(datetime.combine(dia, datetime.min.time()))
    ventas = Venta.objects.filter(creada_en__gte=inicio_dia, creada_en__lt=inicio_dia + timedelta(days=1)) \
        .select_related("usuario", "punto_venta", "pedido")
    if request.user.rol != "ADMIN":
        ventas = ventas.filter(usuario=request.user)
    total = ventas.filter(estado="CONFIRMADA").aggregate(t=Sum("total"))["t"] or 0
    return render(request, "ventas/ventas_lista.html", {"ventas": ventas[:300], "dia": dia, "total": total,
                                                        "form_anular": AnularForm()})


@require_POST
@permiso_requerido("venta.anular")
def venta_anular(request, venta_id):
    form = AnularForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Para anular una venta escribe un motivo (mínimo 5 caracteres).")
        return redirect("ventas_lista")
    with transaction.atomic():
        venta = get_object_or_404(Venta.objects.select_for_update(), pk=venta_id)
        if venta.estado == "ANULADA":
            messages.info(request, "Esa venta ya estaba anulada.")
            return redirect("ventas_lista")
        venta.estado, venta.anulada_por, venta.motivo_anulacion = "ANULADA", request.user, form.cleaned_data["motivo"]
        venta.save()
        Pedido.objects.filter(venta=venta).exclude(estado="ENTREGADO").update(estado="CANCELADO")
        AsignacionMesa.objects.filter(pedido__venta=venta, liberada_en__isnull=True).update(liberada_en=timezone.now())
        auditar(request, "VENTA_ANULADA", "venta", venta.pk, motivo=form.cleaned_data["motivo"], datos={"folio": venta.folio})
    messages.success(request, "Venta N° %d anulada." % venta.folio)
    return redirect("ventas_lista")


# ---------------------------------------------------------------- pedidos
ACCIONES_PEDIDO = {"preparar": ("EN_PREPARACION", "pedido.preparar"), "listo": ("LISTO", "pedido.preparar"),
                   "entregar": ("ENTREGADO", "pedido.entregar")}


@permiso_requerido("pedido.ver")
def pedidos(request):
    activos = (Pedido.objects.filter(estado__in=["RECIBIDO", "EN_PREPARACION", "LISTO"])
               .select_related("venta", "mesa").prefetch_related("detalles__detalle_venta__producto").order_by("recibido_en"))
    ahora = timezone.now()
    tarjetas = []
    for p in activos:
        detalles = list(p.detalles.all())
        if request.user.rol == "CHEF" and not any(d.estacion == "COCINA" for d in detalles):
            continue  # el chef solo ve pedidos que llevan algo de cocina
        tarjetas.append({"pedido": p, "detalles": detalles, "minutos": int((ahora - p.recibido_en).total_seconds() // 60)})
    columnas = [(e, t, [x for x in tarjetas if x["pedido"].estado == e])
                for e, t in (("RECIBIDO", "Recibidos"), ("EN_PREPARACION", "En preparación"), ("LISTO", "Listos para entregar"))]
    return render(request, "ventas/pedidos.html", {"columnas": columnas,
                  "puede_preparar": tiene_permiso(request.user.rol, "pedido.preparar"),
                  "puede_entregar": tiene_permiso(request.user.rol, "pedido.entregar")})


@require_POST
@permiso_requerido("pedido.ver")
def pedido_accion(request, pedido_id, accion):
    if accion not in ACCIONES_PEDIDO:
        raise Http404
    nuevo, permiso = ACCIONES_PEDIDO[accion]
    if not tiene_permiso(request.user.rol, permiso):
        auditar(request, "ACCESO_DENEGADO", "pedido", pedido_id, datos={"accion": accion})
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    with transaction.atomic():
        pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pedido_id)
        if not reglas.transicion_pedido_valida(pedido.estado, nuevo):
            messages.error(request, "Ese pedido no puede pasar de %s a %s." % (pedido.estado, nuevo))
            return redirect("pedidos")
        pedido.estado = nuevo
        if nuevo == "LISTO":
            pedido.listo_en = timezone.now()
        if nuevo == "ENTREGADO":
            pedido.entregado_en, pedido.entregado_por = timezone.now(), request.user
        pedido.save()
        auditar(request, "PEDIDO_" + nuevo, "pedido", pedido.pk)
    return redirect("pedidos")


# ---------------------------------------------------------------- mesas
@permiso_requerido("mesa.operar")
def mesas(request):
    ocupadas = {a.mesa_id: a for a in AsignacionMesa.objects.filter(liberada_en__isnull=True)
                .select_related("pedido__venta")}
    ahora = timezone.now()
    filas = []
    for m in Mesa.objects.select_related("punto_venta").order_by("punto_venta__nombre", "codigo"):
        a = ocupadas.get(m.pk)
        filas.append({"mesa": m, "asignacion": a, "minutos": int((ahora - a.asignada_en).total_seconds() // 60) if a else None})
    libres = [f["mesa"] for f in filas if f["mesa"].habilitada and not f["asignacion"]]
    return render(request, "ventas/mesas.html", {"filas": filas, "libres": libres,
                                                  "puede_gestionar": tiene_permiso(request.user.rol, "mesa.gestionar")})


@require_POST
@permiso_requerido("mesa.operar")
def mesa_liberar(request, mesa_id):
    n = AsignacionMesa.objects.filter(mesa_id=mesa_id, liberada_en__isnull=True).update(liberada_en=timezone.now())
    if n:
        auditar(request, "MESA_LIBERADA", "mesa", mesa_id)
    return redirect("mesas")


@require_POST
@permiso_requerido("mesa.operar")
def mesa_reasignar(request, mesa_id):
    """Pasa el pedido de la mesa indicada a otra mesa libre (el cliente se cambia de mesa)."""
    try:
        with transaction.atomic():
            actual = get_object_or_404(AsignacionMesa.objects.select_for_update().select_related("pedido"),
                                       mesa_id=mesa_id, liberada_en__isnull=True)
            destino = get_object_or_404(Mesa, pk=_entero(request.POST.get("destino")), habilitada=True,
                                        punto_venta_id=actual.mesa.punto_venta_id)
            actual.liberada_en = timezone.now()
            actual.save()
            AsignacionMesa.objects.create(mesa=destino, pedido=actual.pedido, asignada_por=request.user)
            Pedido.objects.filter(pk=actual.pedido_id).update(mesa=destino)
            auditar(request, "MESA_REASIGNADA", "pedido", actual.pedido_id, datos={"desde": actual.mesa.codigo, "hacia": destino.codigo})
    except IntegrityError:
        messages.error(request, "La mesa de destino ya está ocupada.")
    return redirect("mesas")


# ---------------------------------------------------------------- administración (CRUD)
def _lista(request, titulo, columnas, filas, nuevo=None, permiso_nuevo=True):
    return render(request, "ventas/lista.html", {"titulo": titulo, "columnas": columnas, "filas": filas, "nuevo": nuevo})


def _formulario(request, form_clase, instancia, titulo, destino, entidad):
    form = form_clase(request.POST or None, instance=instancia)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                objeto = form.save()
        except IntegrityError:
            form.add_error(None, "Ya existe un registro con esos datos.")
        else:
            auditar(request, "EDITAR" if instancia else "CREAR", entidad, objeto.pk)
            messages.success(request, "Guardado correctamente.")
            return redirect(destino)
    return render(request, "ventas/formulario.html", {"form": form, "titulo": titulo, "volver": destino})


@permiso_requerido("usuarios.gestionar")
def usuarios(request):
    filas = [{"celdas": [u.nombre, u.nombre_usuario, u.get_rol_display(), "Sí" if u.activo else "No"],
              "editar": ("usuario_editar", u.pk)} for u in Usuario.objects.all()]
    return _lista(request, "Usuarios", ["Nombre", "Usuario", "Rol", "Activo"], filas, nuevo=("usuario_nuevo", "Nuevo usuario"))


@permiso_requerido("usuarios.gestionar")
def usuario_form(request, pk=None):
    inst = get_object_or_404(Usuario, pk=pk) if pk else None
    return _formulario(request, UsuarioForm, inst, "Editar usuario" if inst else "Nuevo usuario", "usuarios", "usuario")


@permiso_requerido("puntos_venta.ver")
def puntos_venta(request):
    puede = tiene_permiso(request.user.rol, "puntos_venta.gestionar")
    filas = [{"celdas": [p.nombre, p.tipo, "Sí" if p.activo else "No"], "editar": ("punto_editar", p.pk) if puede else None}
             for p in PuntoVenta.objects.all()]
    return _lista(request, "Puntos de venta", ["Nombre", "Tipo", "Activo"], filas,
                  nuevo=("punto_nuevo", "Nuevo punto de venta") if puede else None)


@permiso_requerido("puntos_venta.gestionar")
def punto_form(request, pk=None):
    inst = get_object_or_404(PuntoVenta, pk=pk) if pk else None
    return _formulario(request, PuntoVentaForm, inst, "Editar punto de venta" if inst else "Nuevo punto de venta", "puntos_venta", "punto_venta")


@permiso_requerido("productos.gestionar")
def productos(request):
    filas = [{"celdas": [p.nombre, p.categoria, "Sí" if p.activo else "No"], "editar": ("producto_editar", p.pk)}
             for p in Producto.objects.all()]
    return _lista(request, "Productos", ["Nombre", "Categoría", "Activo"], filas, nuevo=("producto_nuevo", "Nuevo producto"))


@permiso_requerido("productos.gestionar")
def producto_form(request, pk=None):
    inst = get_object_or_404(Producto, pk=pk) if pk else None
    return _formulario(request, ProductoForm, inst, "Editar producto" if inst else "Nuevo producto", "productos", "producto")


@permiso_requerido("productos.gestionar")
def menus(request):
    items = MenuPuntoVenta.objects.select_related("punto_venta", "producto").order_by("punto_venta__nombre", "producto__nombre")
    filas = [{"celdas": [m.punto_venta.nombre, m.producto.nombre, m.precio_actual, "Sí" if m.disponible else "No"],
              "editar": ("menu_editar", m.pk)} for m in items]
    return _lista(request, "Menú por punto de venta", ["Punto de venta", "Producto", "Precio ($)", "Disponible"], filas,
                  nuevo=("menu_nuevo", "Agregar producto a un punto"))


@permiso_requerido("productos.gestionar")
def menu_form(request, pk=None):
    inst = get_object_or_404(MenuPuntoVenta, pk=pk) if pk else None
    return _formulario(request, MenuForm, inst, "Editar precio y disponibilidad" if inst else "Agregar producto a un punto de venta", "menus", "menu_punto_venta")


@permiso_requerido("mesa.gestionar")
def mesa_form(request):
    return _formulario(request, MesaForm, None, "Nueva mesa", "mesas", "mesa")


@require_POST
@permiso_requerido("mesa.gestionar")
def mesa_alternar(request, mesa_id):
    mesa = get_object_or_404(Mesa, pk=mesa_id)
    if mesa.habilitada and AsignacionMesa.objects.filter(mesa=mesa, liberada_en__isnull=True).exists():
        messages.error(request, "No se puede deshabilitar una mesa ocupada.")
    else:
        mesa.habilitada = not mesa.habilitada
        mesa.save()
        auditar(request, "MESA_HABILITADA" if mesa.habilitada else "MESA_DESHABILITADA", "mesa", mesa.pk)
    return redirect("mesas")


# ---------------------------------------------------------------- reportes
@permiso_requerido("reportes.ver")
def reportes(request):
    hoy = timezone.localdate()
    desde = _fecha_param(request.GET.get("desde"), hoy - timedelta(days=6))
    hasta = _fecha_param(request.GET.get("hasta"), hoy)
    ini = timezone.make_aware(datetime.combine(desde, datetime.min.time()))
    fin = timezone.make_aware(datetime.combine(hasta, datetime.min.time())) + timedelta(days=1)
    confirmadas = Venta.objects.filter(creada_en__gte=ini, creada_en__lt=fin, estado="CONFIRMADA")
    por_punto = confirmadas.values("punto_venta__nombre").annotate(total=Sum("total")).order_by("-total")
    ranking = (DetalleVenta.objects.filter(venta__in=confirmadas).values("producto__nombre")
               .annotate(unidades=Sum("cantidad"), monto=Sum(F("cantidad") * F("precio_aplicado"), output_field=IntegerField())).order_by("-unidades")[:10])
    entregados = Pedido.objects.filter(venta__in=confirmadas, estado="ENTREGADO", entregado_en__isnull=False) \
        .values_list("recibido_en", "entregado_en")
    esperas = [(e - r).total_seconds() / 60 for r, e in entregados]
    return render(request, "ventas/reportes.html", {
        "desde": desde, "hasta": hasta, "total": confirmadas.aggregate(t=Sum("total"))["t"] or 0,
        "cantidad": confirmadas.count(), "por_punto": por_punto, "ranking": ranking,
        "espera_promedio": round(sum(esperas) / len(esperas), 1) if esperas else None,
        "espera_maxima": round(max(esperas), 1) if esperas else None})


@permiso_requerido("consumo.reporte")
def consumo_interno(request):
    hoy = timezone.localdate()
    try:
        anio, mes = [int(x) for x in request.GET.get("mes", "%d-%02d" % (hoy.year, hoy.month)).split("-")]
        inicio = datetime(anio, mes, 1)
    except (ValueError, TypeError):
        inicio = datetime(hoy.year, hoy.month, 1)
    siguiente = datetime(inicio.year + (inicio.month == 12), inicio.month % 12 + 1, 1)
    ini, fin = timezone.make_aware(inicio), timezone.make_aware(siguiente)
    base = Venta.objects.filter(estado="CONFIRMADA", consumo_trabajador__isnull=False, creada_en__gte=ini, creada_en__lt=fin)
    resumen = base.values("consumo_trabajador__nombre").annotate(total=Sum("total")).order_by("consumo_trabajador__nombre")
    detalle = (DetalleVenta.objects.filter(venta__in=base).values("venta__consumo_trabajador__nombre", "producto__nombre")
               .annotate(unidades=Sum("cantidad")).order_by("venta__consumo_trabajador__nombre", "producto__nombre"))
    return render(request, "ventas/consumo.html", {"mes": inicio, "resumen": resumen, "detalle": detalle})


@permiso_requerido("auditoria.ver")
def auditoria(request):
    accion = request.GET.get("accion", "").strip()[:80]
    registros = Auditoria.objects.select_related("usuario")
    if accion:
        registros = registros.filter(accion__icontains=accion)
    return render(request, "ventas/auditoria.html", {"registros": registros[:200], "accion": accion})
