"""Local API glue for opt-in RouterOS QoS. Credentials are not persisted."""
import ipaddress
import threading
import urllib.error
from qos_mikrotik import Client, plan, check, apply, owned

operation_lock = threading.Lock()

def context(data, adapter, devices):
    gateway = ipaddress.IPv4Address(adapter["gateway"])
    pc = ipaddress.IPv4Address(adapter["ip"])
    network = ipaddress.IPv4Network((str(pc), int(adapter["prefix"])), strict=False)
    if gateway not in network or pc == gateway:
        raise ValueError("Se requiere una puerta de enlace local IPv4 directa.")
    # Only the active gateway; no arbitrary URLs, redirects or proxying.
    if data.get("gateway") != str(gateway):
        raise ValueError("La red cambió. Actualiza el panel.")
    return gateway, pc, network

def rules_for(data, adapter, devices):
    gateway, pc, network = context(data, adapter, devices)
    targets = data.get("targets")
    if not isinstance(targets, list) or not 1 <= len(targets) <= 64:
        raise ValueError("Selecciona entre 1 y 64 dispositivos.")
    if any(not isinstance(x, str) for x in targets):
        raise ValueError("Direcciones inválidas.")
    allowed = {x["ip"] for x in devices if x.get("role") == "peer"}
    if not set(targets) <= allowed:
        raise ValueError("Selecciona solo vecinos detectados en la red actual.")
    up, down = data.get("up"), data.get("down")
    if type(up) is not int or type(down) is not int:
        raise ValueError("Los límites deben ser números enteros.")
    return plan(targets, str(network), [str(pc),str(gateway)], up, down)

def execute(data, adapter, devices, client_factory=Client):
    if not isinstance(data, dict):
        raise ValueError("Solicitud inválida.")
    action = data.get("action")
    if action not in ("plan","status","apply","restore"):
        raise ValueError("Acción inválida.")
    gateway, _, _ = context(data, adapter, devices)
    rules = rules_for(data, adapter, devices) if action in ("plan","apply") else None
    if action == "plan":
        return {"rules":rules,"applied":False}
    user,password = data.get("user"),data.get("password")
    if not isinstance(user,str) or not isinstance(password,str) or not user or not password or len(user)>128 or len(password)>512:
        raise ValueError("Introduce las credenciales autorizadas del router.")
    if action in ("apply","restore") and data.get("confirmation") != action.upper():
        raise ValueError("Falta confirmar la operación.")
    with operation_lock:
        client = client_factory("https://"+str(gateway),user,password)
        if action == "status":
            resource, queues, fast = check(client)
            return {"connected":True,"version":resource.get("version"),"fasttrack":fast,
                    "managed":[r for r in queues if owned(r)]}
        if action == "apply":
            resource, _, _ = check(client)
            if not str(resource.get("version","")).startswith("7."):
                raise RuntimeError("Se requiere RouterOS 7.")
            count=apply(client,rules)
            return {"verified":True,"count":count,"applied":True}
        resource, rows, _ = check(client)
        if not str(resource.get("version","")).startswith("7."):
            raise RuntimeError("Se requiere RouterOS 7.")
        managed=[r for r in rows if owned(r)]
        for row in managed:
            client.remove(row)
        if any(owned(r) for r in client.queues()):
            raise RuntimeError("Reversión incompleta: revisa el router.")
        return {"verified":True,"removed":len(managed),"applied":False}
