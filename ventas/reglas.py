"""Reglas de negocio puras (sin Django).

Se dejan separadas de los modelos y las vistas para poder probarlas de forma
rápida y aislada (pruebas unitarias) y para que cualquier integrante del equipo
pueda entenderlas sin conocer el framework.
"""
import re
from datetime import timedelta

MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 15
LARGO_MIN_CLAVE = 10
MAX_COMENTARIO = 250

CATEGORIA_PREPARADOS = "Preparados"
CATEGORIA_TERMINADOS = "Productos terminados"
CATEGORIA_JUEGOS = "Juegos"

ESTACION_COCINA = "COCINA"
ESTACION_BARRA = "BARRA"
ESTACION_JUEGOS = "JUEGOS"

TRANSICIONES_PEDIDO = {
    "RECIBIDO": {"EN_PREPARACION", "CANCELADO"},
    "EN_PREPARACION": {"LISTO", "CANCELADO"},
    "LISTO": {"ENTREGADO", "CANCELADO"},
    "ENTREGADO": set(),
    "CANCELADO": set(),
}


def calcular_total(lineas):
    """lineas: iterable de (cantidad, precio_unitario). Devuelve el total entero (CLP)."""
    total = 0
    for cantidad, precio in lineas:
        if int(cantidad) <= 0 or int(precio) <= 0:
            raise ValueError("Cantidad y precio deben ser mayores que cero.")
        total += int(cantidad) * int(precio)
    return total


def diferencia_caja(fondo_inicial, efectivo_ventas, efectivo_contado):
    """Diferencia al cerrar: contado - (fondo inicial + ventas en efectivo).

    0 = cuadra; negativo = falta dinero; positivo = sobra dinero.
    """
    if efectivo_contado < 0:
        raise ValueError("El efectivo contado no puede ser negativo.")
    return int(efectivo_contado) - (int(fondo_inicial) + int(efectivo_ventas))


def validar_precio_especial(precio_normal, precio_aplicado, motivo, autorizado_por):
    """Un precio distinto al normal exige motivo y una persona que lo autorice."""
    if precio_aplicado is None or int(precio_aplicado) <= 0:
        raise ValueError("El precio aplicado debe ser mayor que cero.")
    if int(precio_aplicado) == int(precio_normal):
        return False  # no hay ajuste
    if not motivo or not str(motivo).strip():
        raise ValueError("Un precio especial requiere un motivo.")
    if not autorizado_por:
        raise ValueError("Un precio especial requiere autorización del administrador.")
    return True


def estacion_para(categoria):
    return {
        CATEGORIA_PREPARADOS: ESTACION_COCINA,
        CATEGORIA_TERMINADOS: ESTACION_BARRA,
        CATEGORIA_JUEGOS: ESTACION_JUEGOS,
    }[categoria]


def limpiar_comentario(texto):
    """Quita caracteres de control y recorta espacios. Lanza error si es muy largo."""
    texto = re.sub(r"[\x00-\x1f\x7f]", " ", texto or "").strip()
    if len(texto) > MAX_COMENTARIO:
        raise ValueError("El comentario no puede superar %d caracteres." % MAX_COMENTARIO)
    return texto


def clave_es_segura(clave):
    """Mínimo 10 caracteres, con al menos una letra y un número."""
    return (
        len(clave or "") >= LARGO_MIN_CLAVE
        and re.search(r"[A-Za-z]", clave) is not None
        and re.search(r"\d", clave) is not None
    )


def esta_bloqueado(bloqueado_hasta, ahora):
    return bloqueado_hasta is not None and bloqueado_hasta > ahora


def registrar_intento_fallido(intentos, ahora):
    """Devuelve (nuevos_intentos, bloqueado_hasta|None)."""
    intentos += 1
    if intentos >= MAX_INTENTOS:
        return 0, ahora + timedelta(minutes=MINUTOS_BLOQUEO)
    return intentos, None


def transicion_pedido_valida(actual, nueva):
    return nueva in TRANSICIONES_PEDIDO.get(actual, set())


def estado_pedido_inicial(estaciones):
    """Estado con el que nace un pedido según lo que se vendió.

    - Solo tickets de juegos: no hay nada que preparar -> ENTREGADO.
    - Nada para cocina (solo barra/juegos): se retira de inmediato -> LISTO.
    - Con productos de cocina: parte en RECIBIDO.
    """
    estaciones = list(estaciones)
    if estaciones and all(e == ESTACION_JUEGOS for e in estaciones):
        return "ENTREGADO"
    if ESTACION_COCINA not in estaciones:
        return "LISTO"
    return "RECIBIDO"


def formato_clp(valor):
    return "$" + format(int(valor), ",").replace(",", ".")
