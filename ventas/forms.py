from django import forms
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from . import reglas
from .models import MenuPuntoVenta, Mesa, Producto, PuntoVenta, Usuario


class UsuarioForm(forms.ModelForm):
    clave = forms.CharField(label="Contraseña", required=False, widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
                            help_text="Mínimo 10 caracteres, con letras y números. En edición, déjala vacía para no cambiarla.")

    class Meta:
        model = Usuario
        fields = ["nombre", "nombre_usuario", "rol", "activo"]

    def clean_clave(self):
        clave = self.cleaned_data.get("clave", "")
        if not self.instance.pk and not clave:
            raise forms.ValidationError("La contraseña es obligatoria al crear un usuario.")
        if clave:
            if not reglas.clave_es_segura(clave):
                raise forms.ValidationError("La contraseña debe tener al menos 10 caracteres, con letras y números.")
            validate_password(clave, self.instance)
        return clave

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("clave"):
            usuario.set_password(self.cleaned_data["clave"])
        if not usuario.activo and usuario.desactivado_en is None:
            usuario.desactivado_en = timezone.now()
        if usuario.activo:
            usuario.desactivado_en = None
        if commit:
            usuario.save()
        return usuario


class PuntoVentaForm(forms.ModelForm):
    class Meta:
        model = PuntoVenta
        fields = ["nombre", "tipo", "activo"]


class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = ["nombre", "categoria", "activo"]


class MenuForm(forms.ModelForm):
    class Meta:
        model = MenuPuntoVenta
        fields = ["punto_venta", "producto", "precio_actual", "disponible"]

    def clean_precio_actual(self):
        precio = self.cleaned_data["precio_actual"]
        if precio < 1:
            raise forms.ValidationError("El precio debe ser mayor que cero.")
        return precio


class MesaForm(forms.ModelForm):
    class Meta:
        model = Mesa
        fields = ["punto_venta", "codigo", "habilitada"]

    def clean_codigo(self):
        return self.cleaned_data["codigo"].strip().upper()


class AbrirCajaForm(forms.Form):
    punto_venta = forms.ModelChoiceField(queryset=PuntoVenta.objects.none(), label="Punto de venta")
    fondo_inicial = forms.IntegerField(min_value=0, max_value=5000000, label="Fondo inicial de caja chica ($)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["punto_venta"].queryset = PuntoVenta.objects.filter(activo=True)


class CerrarCajaForm(forms.Form):
    efectivo_contado = forms.IntegerField(min_value=0, max_value=50000000, label="Efectivo contado ($)")


class AnularForm(forms.Form):
    motivo = forms.CharField(max_length=250, min_length=5, label="Motivo de la anulación")
