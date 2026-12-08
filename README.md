# Sistema de ventas Parque Safari (Django)

Proyecto Integrado · Evaluación 3. Aplicación web para agilizar las ventas en los locales del Parque Safari (Rancagua).

## Qué incluye
- `ventas/`: aplicación Django (modelos, vistas, plantillas, pruebas, comandos).
- `ventas/reglas.py`: reglas de negocio puras (se prueban sin base de datos).
- `docs/parque_safari_schema.sql`: script PostgreSQL equivalente a las migraciones.
- `deploy/`: servicio systemd, configuración de Nginx y respaldo diario.

## Roles
Administrador, cajero, mesero y chef. Los permisos están en `ventas/permisos.py`.

## A. Probar en tu computador (SQLite)

1. **Instalar Python.** Descargar Python 3.12 desde python.org (marcar «Add Python to PATH») y comprobar la versión.

```
python --version
```

2. **Descargar el proyecto.** Descomprimir la carpeta del proyecto y abrir una terminal dentro de ella.

```
cd parque_safari_django
```

3. **Crear el entorno virtual.** Un entorno virtual es una «caja» donde se instalan las librerías del proyecto sin mezclarlas con las del computador.

```
python -m venv .venv
.venv\Scripts\activate        (Linux/Mac: source .venv/bin/activate)
```

4. **Instalar las librerías.** Instala Django, el conector de PostgreSQL y Gunicorn.

```
pip install -r requirements.txt
```

5. **Crear el archivo de configuración.** Copiar .env.example como .env. Para probar en el computador dejar DJANGO_DEBUG=1.

```
copy .env.example .env        (Linux/Mac: cp .env.example .env)
```

6. **Crear las tablas.** Django lee los modelos y crea las tablas de la base de datos.

```
python manage.py makemigrations ventas
python manage.py migrate
```

7. **Cargar datos de prueba.** Crea usuarios, locales, productos, menús y mesas de demostración. Pide una contraseña para los usuarios de prueba.

```
python manage.py cargar_datos_demo
```

8. **Ejecutar las pruebas automáticas.** Corre todas las pruebas de seguridad, flujo y rendimiento.

```
python manage.py test -v 2
```

9. **Levantar el sistema.** Inicia el servidor de desarrollo y abre el navegador en http://127.0.0.1:8000

```
python manage.py runserver
```

## B. Instalar en el servidor del parque (Ubuntu + PostgreSQL)

1. **Preparar el servidor Ubuntu.** Actualizar e instalar Python, PostgreSQL, Nginx y Certbot (certificado HTTPS).

```
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-venv postgresql nginx certbot python3-certbot-nginx
```

2. **Crear la base de datos y su usuario.** El usuario de la aplicación tiene permisos mínimos, distinto del administrador de PostgreSQL.

```
sudo -u postgres psql
CREATE DATABASE parque_safari;
CREATE ROLE safari_app LOGIN PASSWORD 'clave-larga-y-unica';
GRANT ALL ON DATABASE parque_safari TO safari_app;
\c parque_safari
GRANT ALL ON SCHEMA public TO safari_app;
```

3. **Copiar el proyecto y su entorno.** Dejar la aplicación en /opt/safari/app con su propio entorno virtual.

```
sudo adduser --system --group safari
sudo mkdir -p /opt/safari && sudo chown safari: /opt/safari
sudo -u safari python3 -m venv /opt/safari/venv
sudo -u safari /opt/safari/venv/bin/pip install -r /opt/safari/app/requirements.txt
```

4. **Configurar el .env de producción.** DJANGO_DEBUG=0, clave secreta larga, hosts permitidos y datos de PostgreSQL. El archivo solo lo puede leer el usuario safari.

```
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
sudo chmod 600 /opt/safari/app/.env
```

5. **Crear tablas, estáticos y administrador.** Crea las tablas, junta los archivos CSS/JS y crea el primer administrador. «check --deploy» revisa la configuración de seguridad.

```
cd /opt/safari/app
/opt/safari/venv/bin/python manage.py migrate
/opt/safari/venv/bin/python manage.py collectstatic --noinput
/opt/safari/venv/bin/python manage.py crear_admin jefe --nombre "Jefe de local"
/opt/safari/venv/bin/python manage.py check --deploy
```

6. **Dejar la aplicación como servicio.** Gunicorn ejecuta la aplicación y systemd la reinicia si falla o si se reinicia el servidor.

```
sudo cp deploy/safari.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now safari
sudo systemctl status safari
```

7. **Configurar Nginx y HTTPS.** Nginx recibe las conexiones, fuerza HTTPS y entrega los archivos estáticos.

```
sudo cp deploy/nginx_safari.conf /etc/nginx/sites-available/safari
sudo ln -s /etc/nginx/sites-available/safari /etc/nginx/sites-enabled/
sudo certbot --nginx -d ventas.parquesafari.cl
sudo nginx -t && sudo systemctl reload nginx
```

8. **Programar el respaldo diario.** Copia cifrada de la base todos los días a las 3:00; se guardan 30 días.

```
sudo cp deploy/respaldo_diario.sh /opt/safari/
sudo crontab -e   →   0 3 * * * /opt/safari/respaldo_diario.sh
```

9. **Verificación final.** Ingresar con el administrador, abrir jornada, abrir caja, hacer una venta de prueba y revisar la auditoría.

```
(desde el navegador)
```

## Notas
- Las pruebas se ejecutan con `python manage.py test`; las de `test_reglas.py` también con `python -m unittest ventas.tests.test_reglas`.
- En producción la aplicación exige HTTPS (las cookies son seguras). Para probar sin HTTPS usa `DJANGO_DEBUG=1`.
- Cambia siempre las contraseñas de demostración antes de usar el sistema con datos reales.
