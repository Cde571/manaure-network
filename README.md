# Manaure Network Control

Monitor local de red para Windows 10/11, con interfaz inspirada en SwiftUI. No requiere cuenta ni credenciales del router.

## Inicio rápido
1. Instala Python 3.10 o superior y Git si deseas clonar el repositorio.
2. Descarga o clona este proyecto.
3. Ejecuta `Iniciar-Manaure.cmd` o `python server.py`.
4. Abre http://127.0.0.1:8765/ en tu navegador.

No hay dependencias externas de Python. Usa PowerShell incluido en Windows. El servidor escucha exclusivamente en loopback; no expone el panel a la LAN. Puerto alternativo: `python server.py --port 8766`.

## Funciones
- Detección automática de la interfaz IPv4 y puerta de enlace según las métricas de rutas de Windows.
- Latencia ICMP al gateway y a 1.1.1.1, historial de hasta 120 muestras y estimación de pérdida.
- Vecinos IPv4 observados en la caché de Windows: no es un inventario exhaustivo ni un escaneo.
- Velocidad de enlace del adaptador, no velocidad real de internet.
- Acceso al panel de administración del gateway, cuando exista.
- Temas claro y oscuro, perfil Turbo y límites **propuestos**, guardados en el navegador.

## Límites y privacidad
Compatible con redes IPv4 accesibles desde Windows, por Wi-Fi o Ethernet. Redes IPv6-only, VPN, VLAN y adaptadores virtuales pueden requerir ajustes. No existe integración QoS universal: los perfiles no cambian el tráfico, no bloquean dispositivos y no modifican contraseñas. Para QoS efectivo se requiere una integración autorizada con un router compatible. La aplicación no recopila telemetría ni transmite las IP/MAC locales a servidores externos; las pruebas de latencia envían ICMP a 1.1.1.1. El historial permanece en memoria y se pierde al reiniciar. Usa el panel exclusivamente en redes que estés autorizado a administrar.

## Integración QoS experimental
Para MikroTik RouterOS 7 existe un controlador opcional por terminal, con HTTPS, lectura de reglas y reversión. También está disponible en el panel Integración de router (2.3): comprobar, seleccionar vecinos, previsualizar, aplicar y retirar reglas. El perfil Turbo por sí solo no aplica cambios. No se ha probado en hardware. Consulta [QOS.md](QOS.md).

## Pruebas
```powershell
python -m unittest -v
python -m py_compile server.py
```

## Licencia
MIT.
