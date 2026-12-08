"""Cabeceras de seguridad adicionales (Content-Security-Policy y similares)."""


class CabecerasSeguridadMiddleware:
    CSP = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        respuesta.setdefault("Content-Security-Policy", self.CSP)
        respuesta.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        respuesta.setdefault("Cache-Control", "no-store")  # no guardar pantallas con datos en caché
        return respuesta
