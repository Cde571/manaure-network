"""Local Windows network monitor. No credentials, scans or router writes."""
import argparse
import ssl
import urllib.error
from qos_api import execute
import ipaddress
import json
import os
import pathlib
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
lock = threading.Lock()
state = {"history": [], "devices": [], "adapter": {}, "error": None}
DISCOVERY = r"""
$ErrorActionPreference='Stop'
$r=Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' |
 Where-Object {$_.NextHop -ne '0.0.0.0'} | ForEach-Object {
 $i=Get-NetIPInterface -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue
 if($i -and $i.ConnectionState -eq 'Connected') {
 [pscustomobject]@{Route=$_;Metric=([int]$_.RouteMetric+[int]$i.InterfaceMetric)}
 }} | Sort-Object Metric | Select-Object -First 1
if(!$r){throw 'No active IPv4 default route'}
$a=Get-NetIPConfiguration -InterfaceIndex $r.Route.InterfaceIndex
$n=Get-NetAdapter -InterfaceIndex $a.InterfaceIndex -ErrorAction SilentlyContinue
$p=Get-NetConnectionProfile -InterfaceIndex $a.InterfaceIndex -ErrorAction SilentlyContinue | Select-Object -First 1
$ip=$a.IPv4Address | Where-Object {$_.IPAddress -notlike '169.254.*'} | Select-Object -First 1
$v=Get-NetNeighbor -InterfaceIndex $a.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
 Where-Object {$_.State -in @('Reachable','Stale','Delay','Probe','Permanent') -and $_.LinkLayerAddress -match '^[0-9A-Fa-f]{2}(-[0-9A-Fa-f]{2}){5}$' -and $_.LinkLayerAddress -notin @('FF-FF-FF-FF-FF-FF','00-00-00-00-00-00')} |
 ForEach-Object {[pscustomobject]@{IPAddress=$_.IPAddress;LinkLayerAddress=$_.LinkLayerAddress;State=$_.State.ToString()}}
[pscustomobject]@{ip=$ip.IPAddress;prefix=$ip.PrefixLength;gateway=$r.Route.NextHop;mac=$n.MacAddress;link=$n.LinkSpeed;network=$p.Name;adapter=$n.InterfaceDescription;interface=$a.InterfaceAlias;neighbors=@($v)}|ConvertTo-Json -Depth 5 -Compress
"""
def run(args):
    try:
        return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=12, creationflags=CREATE).decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""

def ps(code):
    return run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + code])

def ping(host):
    if not host:
        return None
    # The ICMP reply format is language-independent via .NET Ping.
    try:
        host = str(ipaddress.ip_address(host))
    except ValueError:
        return None
    out = ps("$p=New-Object System.Net.NetworkInformation.Ping; try{$r=$p.Send('" + host + "',1200); if($r.Status -eq 'Success'){$r.RoundtripTime}}finally{$p.Dispose()}")
    return int(out.strip()) if out.strip().isdigit() else None

def normalize(data):
    ip = ipaddress.IPv4Address(data["ip"])
    net = ipaddress.IPv4Network((str(ip), int(data["prefix"])), strict=False)
    gateway = ipaddress.IPv4Address(data["gateway"])
    devices = [{"ip": str(ip), "mac": data.get("mac"), "name": "Este equipo", "status": "Local", "role": "pc"}]
    seen = {ip}
    for n in data.get("neighbors") or []:
        try:
            addr = ipaddress.IPv4Address(n["IPAddress"])
        except (ValueError, KeyError):
            continue
        if addr in seen or addr.is_multicast or addr.is_unspecified or addr == net.broadcast_address:
            continue
        if addr not in net and addr != gateway:
            continue
        seen.add(addr)
        router = addr == gateway
        devices.append({"ip": str(addr), "mac": n.get("LinkLayerAddress"), "name": "Router principal" if router else "Dispositivo sin identificar", "status": n.get("State"), "role": "router" if router else "peer"})
    return devices

def neighbors():
    try:
        data = json.loads(ps(DISCOVERY))
        devices = normalize(data)
        data.pop("neighbors", None)
    except (ValueError, TypeError, KeyError, AttributeError):
        with lock:
            state.update(adapter={}, devices=[], error="No se pudo detectar una ruta IPv4 activa")
        return
    with lock:
        old = state["adapter"]
        if old and (old.get("gateway"), old.get("ip"), old.get("interface")) != (data.get("gateway"), data.get("ip"), data.get("interface")):
            state["history"] = []
        state.update(adapter=data, devices=devices, error=None)

def loop():
    last = -100
    with ThreadPoolExecutor(max_workers=2) as pool:
        while True:
            if time.monotonic() - last > 20:
                neighbors()
                last = time.monotonic()
            with lock:
                gateway = state["adapter"].get("gateway")
            a = pool.submit(ping, gateway)
            b = pool.submit(ping, "1.1.1.1")
            sample = {"t": int(time.time()), "lan": a.result(), "wan": b.result()}
            with lock:
                state["history"] = (state["history"] + [sample])[-120:]
            time.sleep(3)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            self.send_error(403)
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/status":
            with lock:
                body = json.dumps(state, ensure_ascii=False).encode()
            kind = "application/json; charset=utf-8"
        elif path in ("/", "/index.html"):
            body = (ROOT / "index.html").read_bytes()
            kind = "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host")
        allowed = (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")
        if host not in allowed or origin != "http://" + host or self.headers.get("X-Manaure-Request") != "qos-v1":
            self.send_error(403)
            return
        if self.path != "/api/qos" or self.headers.get_content_type() != "application/json":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384:
                raise ValueError("Solicitud demasiado grande o vacía.")
            data = json.loads(self.rfile.read(size))
            neighbors()
            with lock:
                adapter = dict(state["adapter"])
                devices = list(state["devices"])
            result = execute(data, adapter, devices)
            code, payload = 200, {"ok": True, "result": result}
        except urllib.error.HTTPError as exc:
            code, payload = 502, {"ok": False, "error": f"Router respondió HTTP {exc.code}; comprueba permisos y REST."}
        except (urllib.error.URLError, ssl.SSLError, OSError):
            code, payload = 502, {"ok": False, "error": "No se pudo conectar por HTTPS confiable al router. Comprueba REST y certificado."}
        except (KeyError, TypeError):
            code, payload = 400, {"ok": False, "error": "No hay red IPv4 activa o la solicitud es inválida."}
        except (ValueError, RuntimeError) as exc:
            code, payload = 400, {"ok": False, "error": str(exc)}
        except Exception:
            code, payload = 500, {"ok": False, "error": "Error inesperado. Comprueba las colas del router antes de reintentar."}
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("This version requires Windows 10/11.")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    threading.Thread(target=loop, daemon=True).start()
    print(f"Manaure Network Control: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
