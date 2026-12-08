/* Caja registradora: arma el carrito en la pantalla y lo envía como JSON al servidor.
   El servidor vuelve a validar todo (precios, disponibilidad, permisos): este archivo solo ayuda al cajero. */
(function () {
  "use strict";
  var carrito = []; // {producto, nombre, categoria, precio, cantidad, comentario, precio_especial, motivo}
  var lista = document.getElementById("lineas");
  var totalEl = document.getElementById("total");
  var campo = document.getElementById("campo-carrito");
  var formulario = document.getElementById("form-venta");
  if (!lista || !formulario) { return; }

  function clp(n) { return "$" + String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, "."); }
  function precioDe(l) { return l.precio_especial ? Number(l.precio_especial) : l.precio; }

  function crear(tag, texto, clase) {
    var e = document.createElement(tag);
    if (texto !== undefined) { e.textContent = texto; }   // textContent: nunca interpreta HTML
    if (clase) { e.className = clase; }
    return e;
  }

  function botonCantidad(simbolo, accion, i, etiqueta) {
    var b = crear("button", simbolo);
    b.type = "button"; b.setAttribute("aria-label", etiqueta);
    b.addEventListener("click", accion.bind(null, i));
    return b;
  }

  function pintar() {
    lista.textContent = "";
    var total = 0;
    carrito.forEach(function (l, i) {
      total += precioDe(l) * l.cantidad;
      var li = crear("div", undefined, "linea");
      var fila = crear("div", undefined, "fila");
      fila.appendChild(crear("strong", l.nombre));
      fila.appendChild(crear("span", clp(precioDe(l) * l.cantidad)));
      li.appendChild(fila);

      var f2 = crear("div", undefined, "fila");
      var cant = crear("div", undefined, "cant");
      cant.appendChild(botonCantidad("−", function (k) { cambiar(k, -1); }, i, "Quitar una unidad"));
      cant.appendChild(crear("strong", String(l.cantidad)));
      cant.appendChild(botonCantidad("+", function (k) { cambiar(k, 1); }, i, "Agregar una unidad"));
      f2.appendChild(cant);
      var q = crear("button", "Quitar", "btn sec chico"); q.type = "button";
      q.addEventListener("click", function () { carrito.splice(i, 1); pintar(); });
      f2.appendChild(q);
      li.appendChild(f2);

      if (l.categoria === "Preparados") {
        var c = crear("input"); c.type = "text"; c.maxLength = 250; c.placeholder = "Comentario (ej: sin mayonesa)";
        c.value = l.comentario || ""; c.setAttribute("aria-label", "Comentario para cocina");
        c.addEventListener("input", function () { l.comentario = c.value; });
        li.appendChild(c);
      }
      var p = crear("input"); p.type = "number"; p.min = "1"; p.placeholder = "Precio especial (convenio)";
      p.value = l.precio_especial || ""; p.setAttribute("aria-label", "Precio especial");
      p.addEventListener("change", function () { l.precio_especial = p.value; pintar(); });
      li.appendChild(p);
      if (l.precio_especial && Number(l.precio_especial) !== l.precio) {
        var m = crear("input"); m.type = "text"; m.maxLength = 250; m.placeholder = "Motivo del precio especial";
        m.value = l.motivo || ""; m.setAttribute("aria-label", "Motivo del precio especial");
        m.addEventListener("input", function () { l.motivo = m.value; });
        li.appendChild(m);
      }
      lista.appendChild(li);
    });
    if (!carrito.length) { lista.appendChild(crear("p", "Toca un producto para agregarlo.", "ayuda")); }
    totalEl.textContent = clp(total);
    var hayEspecial = carrito.some(function (l) { return l.precio_especial && Number(l.precio_especial) !== l.precio; });
    document.getElementById("bloque-autoriza").classList.toggle("oculto", !hayEspecial);
  }

  function cambiar(i, delta) {
    carrito[i].cantidad = Math.min(99, carrito[i].cantidad + delta);
    if (carrito[i].cantidad < 1) { carrito.splice(i, 1); }
    pintar();
  }

  function agregar(boton, extra) {
    var id = Number(boton.dataset.id);
    var existente = carrito.filter(function (l) { return l.producto === id && !l.precio_especial && !(extra && extra.comentario); })[0];
    if (existente && !extra) { existente.cantidad = Math.min(99, existente.cantidad + 1); }
    else {
      carrito.push({ producto: id, nombre: boton.dataset.nombre, categoria: boton.dataset.categoria,
                     precio: Number(boton.dataset.precio), cantidad: (extra && extra.cantidad) || 1,
                     comentario: (extra && extra.comentario) || "", precio_especial: (extra && extra.precio_especial) || "",
                     motivo: (extra && extra.motivo) || "" });
    }
    pintar();
  }

  Array.prototype.forEach.call(document.querySelectorAll(".producto"), function (b) {
    b.addEventListener("click", function () { agregar(b); });
  });

  // Modalidad y medio de pago: muestran solo los campos que corresponden.
  function actualizar() {
    var modalidad = formulario.elements.modalidad.value;
    document.getElementById("bloque-mesa").classList.toggle("oculto", modalidad !== "MESA");
    document.getElementById("bloque-trabajador").classList.toggle("oculto", formulario.elements.medio.value !== "CONSUMO_INTERNO");
  }
  Array.prototype.forEach.call(formulario.querySelectorAll("input[name=modalidad], select[name=medio]"), function (e) {
    e.addEventListener("change", actualizar);
  });
  actualizar();

  formulario.addEventListener("submit", function (ev) {
    if (!carrito.length) { ev.preventDefault(); alertar("Agrega al menos un producto."); return; }
    campo.value = JSON.stringify(carrito.map(function (l) {
      return { producto: l.producto, cantidad: l.cantidad, comentario: l.comentario,
               precio_especial: l.precio_especial ? Number(l.precio_especial) : null, motivo: l.motivo };
    }));
  });
  function alertar(texto) { var a = document.getElementById("aviso-js"); a.textContent = texto; a.classList.remove("oculto"); }

  // Recupera el carrito si el servidor rechazó la venta (por ejemplo, mesa ocupada).
  var previo = document.getElementById("carrito-previo");
  if (previo) {
    try {
      JSON.parse(previo.textContent).forEach(function (l) {
        var boton = document.querySelector('.producto[data-id="' + Number(l.producto) + '"]');
        if (boton) { agregar(boton, { cantidad: Number(l.cantidad) || 1, comentario: l.comentario || "", precio_especial: l.precio_especial || "", motivo: l.motivo || "" }); }
      });
    } catch (e) { /* si falla, el cajero empieza de nuevo */ }
  }
  pintar();
})();
