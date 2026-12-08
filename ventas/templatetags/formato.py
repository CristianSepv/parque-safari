from django import template

from ventas.reglas import formato_clp

register = template.Library()


@register.filter
def clp(valor):
    """Muestra un número como pesos chilenos: 12500 -> $12.500"""
    try:
        return formato_clp(valor)
    except (TypeError, ValueError):
        return "-"


@register.filter
def minutos(delta):
    if delta is None:
        return "-"
    return "%d min" % round(delta.total_seconds() / 60)
