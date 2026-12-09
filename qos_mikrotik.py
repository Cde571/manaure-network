"""Opt-in MikroTik RouterOS 7 QoS over authenticated HTTPS.
Only manages explicitly chosen IPv4 hosts, never the protected PC/gateway.
"""
import argparse
import base64
import getpass
import ipaddress
import json
import re
import ssl
import urllib.request
import urllib.parse

PREFIX = "manaure-qos-"
MARK = "Manaure Network Control managed queue"
def ipv4(value):
    return ipaddress.IPv4Address(value)
def enabled(row):
    return str(row.get("disabled", "false")).lower() not in ("true", "yes")
def owned(row):
    return str(row.get("name", "")).startswith(PREFIX) and row.get("comment") == MARK
def plan(targets, network, protected, up, down):
    net = ipaddress.IPv4Network(network, strict=True)
    protected = {ipv4(x) for x in protected}
    if not (1 <= up <= 10000 and 1 <= down <= 10000):
        raise ValueError("Rates must be 1-10000 Mbps")
    result = []
    for ip in sorted({ipv4(x) for x in targets}):
        if ip not in net or ip in protected or ip in (net.network_address, net.broadcast_address) or ip.is_multicast or ip.is_unspecified:
            raise ValueError("Invalid or protected target: " + str(ip))
        result.append({"name": PREFIX + str(ip), "target": str(ip) + "/32",
                       "max-limit": str(up*1000000) + "/" + str(down*1000000),
                       "comment": MARK, "disabled": "false"})
    if not result:
        raise ValueError("At least one target is required")
    return result

class Client:
    def __init__(self, url, user, password, cafile=None):
        p = urllib.parse.urlsplit(url)
        if p.scheme != "https" or not p.hostname or p.username or p.password or p.path not in ("", "/") or p.query or p.fragment:
            raise ValueError("Use the router's HTTPS origin without credentials or path")
        self.url = url.rstrip("/") + "/rest"
        self.auth = "Basic " + base64.b64encode((user+":"+password).encode()).decode()
        self.ctx = ssl.create_default_context(cafile=cafile)
        # No proxies or redirects: never forward router credentials elsewhere.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=self.ctx), NoRedirect())
    def request(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url+path, data=data, method=method,
            headers={"Authorization":self.auth,"Content-Type":"application/json","Accept":"application/json"})
        with self.opener.open(req, timeout=15) as response:
            raw = response.read()
        return json.loads(raw) if raw else None
    def queues(self):
        return self.request("GET", "/queue/simple")
    def remove(self, row):
        if not owned(row):
            raise ValueError("Refusing to remove a non-Manaure queue")
        rid = row[".id"]
        if not re.fullmatch(r"\*[0-9A-Fa-f]+", rid):
            raise ValueError("Unexpected RouterOS record ID")
        self.request("DELETE", "/queue/simple/"+urllib.parse.quote(rid,safe=""))

def check(client):
    resource = client.request("GET","/system/resource")
    queues = client.queues()
    firewall = client.request("GET","/ip/firewall/filter")
    fast = any(r.get("action") == "fasttrack-connection" and enabled(r) for r in firewall)
    return resource, queues, fast

def apply(client, rules):
    _, existing, fast = check(client)
    if fast:
        raise RuntimeError("Active FastTrack may bypass simple queues; ask your administrator to configure exclusions first.")
    if any(enabled(r) and not owned(r) for r in existing):
        raise RuntimeError("Existing active non-Manaure queues detected. Review precedence manually; no changes made.")
    if any(owned(r) for r in existing):
        raise RuntimeError("Existing Manaure rules detected. Restore first; no changes made.")
    names = {r["name"] for r in rules}
    if any(r.get("name") in names for r in existing):
        raise RuntimeError("Queue name collision; no changes made.")
    try:
        for rule in rules:
            client.request("PUT","/queue/simple",rule)
        actual = {r.get("name"):r for r in client.queues() if owned(r)}
        for rule in rules:
            found = actual.get(rule["name"],{})
            if (not found or not enabled(found) or str(found.get("target")) != rule["target"]
                or str(found.get("max-limit")) != rule["max-limit"]):
                raise RuntimeError("Router read-back verification failed")
    except Exception:
        try:
            for r in client.queues():
                if owned(r) and r.get("name") in names:
                    client.remove(r)
        except Exception:
            raise RuntimeError("Apply failed; rollback incomplete. Inspect Manaure queues on router.")
        raise
    return len(rules)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["status","plan","apply","restore"])
    p.add_argument("--url",help="HTTPS origin of RouterOS 7")
    p.add_argument("--user",help="Authorized router user")
    p.add_argument("--ca",help="PEM CA or trusted router certificate")
    p.add_argument("--network",help="Actual LAN CIDR")
    p.add_argument("--protect",nargs="+",help="PC, gateway and other protected IPv4 addresses")
    p.add_argument("--target",nargs="+",help="Explicit authorized peer IPv4 addresses")
    p.add_argument("--up",type=int,default=2)
    p.add_argument("--down",type=int,default=5)
    args=p.parse_args()
    rules=None
    if args.action in ("plan","apply"):
        if not args.network or not args.protect or len(set(args.protect))<2 or not args.target:
            p.error("Provide --network, --protect PC_IP GATEWAY_IP and --target IP...")
        rules=plan(args.target,args.network,args.protect,args.up,args.down)
        print(json.dumps(rules,indent=2))
        if args.action=="plan": return
    if not args.url or not args.user:
        p.error("Provide --url and --user")
    client=Client(args.url,args.user,getpass.getpass("Router password: "),args.ca)
    if args.action=="status":
        resource,queues,fast=check(client)
        print(json.dumps({"resource":resource,"managed": [r for r in queues if owned(r)],"fasttrack_active":fast},indent=2))
    elif args.action=="apply":
        if input("Type APPLY to install these rules on your authorized router: ")!="APPLY": return
        print("Rules read back from router:",apply(client,rules))
        print("Traffic enforcement still needs testing from the target devices.")
    else:
        rows=[r for r in client.queues() if owned(r)]
        print("Manaure rules to remove:",[r["name"] for r in rows])
        if input("Type RESTORE to remove only Manaure rules: ")!="RESTORE": return
        for r in rows: client.remove(r)
        if any(owned(r) for r in client.queues()): raise RuntimeError("Restore incomplete")
        print("Manaure rules removed and verified.")

if __name__=="__main__":
    try: main()
    except (ValueError,RuntimeError,OSError) as exc:
        raise SystemExit(str(exc))
