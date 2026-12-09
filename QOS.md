# QoS opcional: MikroTik RouterOS 7

Integración experimental por HTTPS REST, disponible por terminal y desde el dashboard. No probada en hardware real. Requiere permiso de administración, servicio www-ssl, certificado HTTPS confiable y permisos de lectura/escritura de colas. No funciona con el LATIC HG102DWT salvo que se desarrolle un controlador oficial específico.

## Uso

Los siguientes IP son ejemplos reservados para documentación; reemplázalos por la subred real y los equipos que administras. Reserva las IP mediante DHCP en el router. Protege como mínimo el PC y la puerta de enlace. Solo se limitan los destinos explícitos, no todos los clientes presentes o futuros. No se modifica FastTrack ni otras reglas existentes.

```powershell
python qos_mikrotik.py plan --network 192.0.2.0/24 --protect 192.0.2.1 192.0.2.2 --target 192.0.2.5 --up 2 --down 5
python qos_mikrotik.py status --url https://router.example --user manaure --ca router-ca.pem
python qos_mikrotik.py apply --url https://router.example --user manaure --ca router-ca.pem --network 192.0.2.0/24 --protect 192.0.2.1 192.0.2.2 --target 192.0.2.5 --up 2 --down 5
python qos_mikrotik.py restore --url https://router.example --user manaure --ca router-ca.pem
```

La contraseña se pide por terminal y no se guarda. El certificado debe corresponder al nombre del router. El programa rechaza HTTP, colisiones y colas activas ajenas; también rechaza FastTrack activo por precaución. Verifica la configuración leyendo de nuevo las colas y, si falla, intenta retirar solo las reglas creadas. Si la reversión falla, revisa las colas Manaure manualmente. La verificación de reglas no demuestra rendimiento: mide tráfico desde los clientes. No garantiza prioridad absoluta ni reserva de ancho de banda.

Documentación oficial:
- https://manual.mikrotik.com/docs/developer-guides/rest-api/
- https://manual.mikrotik.com/docs/firewall-and-quality-of-service/queues/simple-queue/
