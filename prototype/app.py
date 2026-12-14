"""Promise Bond Network demo server. Python standard library only.

Run: python3 app.py  then open http://127.0.0.1:8791
Synthetic data only. Independent prototype, no GO-GENIE branding or real data.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import core

PARTNERS = core.seed_partners()
ORDERS = core.seed_orders(PARTNERS)
BY_ID = {p.id: p for p in PARTNERS}

SAMPLE_CATALOG = [
    {"sku": "kb serum 01", "name": "  vitamin c SERUM set ", "weight": "0.4 kg", "dims": "12x8x8"},
    {"sku": "KB-SERUM-01", "name": "Vitamin C Serum Set", "weight": "", "dims": ""},
    {"sku": "shoe-run-42", "name": "running sneakers", "weight": "1.1", "dims": "32x22x12"},
    {"sku": "", "name": "glass flower kit", "weight": "", "dims": ""},
    {"sku": "pet-3kg", "name": "Pet Food 3kg", "weight": "3.0 kg", "dims": "40x30x15"},
]

SAMPLE_DOCS_BAD = {"invoice_sku": "KB-001", "packing_sku": "KB-002", "invoice_qty": 120, "packing_qty": 118,
                   "customs_description": "cosmetics", "declared_value": 4200, "destination": "VN", "hs_code": ""}
SAMPLE_DOCS_GOOD = {"invoice_sku": "KB-001", "packing_sku": "KB-001", "invoice_qty": 120, "packing_qty": 120,
                    "customs_description": "Vitamin C serum, 30ml glass bottles, retail packed", "declared_value": 4200,
                    "destination": "VN", "hs_code": "3304.99"}


def order_by_id(order_id: str):
    return next((o for o in ORDERS if o.id == order_id), ORDERS[0])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/dashboard":
            self.send_json(core.dashboard(PARTNERS, ORDERS))
        elif path == "/api/evaluate":
            self.send_json(core.evaluate())
        elif path == "/api/onboarding":
            self.send_json(core.onboarding_autopilot(SAMPLE_CATALOG))
        elif path == "/api/cross-border":
            self.send_json({"before": core.cross_border_check(SAMPLE_DOCS_BAD),
                            "after_fix": core.cross_border_check(SAMPLE_DOCS_GOOD)})
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        global PARTNERS, ORDERS, BY_ID
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length) or b"{}")
        order = order_by_id(str(data.get("order_id", "")))
        partner = BY_ID[order.partner_id]
        if path == "/api/recover":
            rec = core.recommend_recovery(order, partner, PARTNERS)
            if rec["action"] == "reassign_partner" and "target" in rec:
                order.partner_id = rec["target"]["partner"]["id"]
            order.status = "recovered"
            order.recovery = rec["detail"]
            order.sla_minutes_left += 45
            order.scan_gap_min = 4
            order.evidence.append({"checkpoint": "recovery_started", "proof": "system_action", "verified": True, "confidence": 0.97})
            self.send_json({"order_id": order.id, "recovery": rec, "dashboard": core.dashboard(PARTNERS, ORDERS)})
        elif path == "/api/settle":
            self.send_json({"order_id": order.id, "settlement": core.settle_promise(order, partner),
                            "dashboard": core.dashboard(PARTNERS, ORDERS)})
        elif path == "/api/negotiate":
            self.send_json(core.negotiate_capacity(order, PARTNERS))
        elif path == "/api/allocate":
            self.send_json(core.allocate_partner(order, PARTNERS, exclude={partner.id}))
        elif path == "/api/support":
            self.send_json(core.support_answer(order, partner))
        elif path == "/api/verify":
            self.send_json(core.verify_handoff(str(data.get("checkpoint", "delivered")),
                                               str(data.get("proof", "photo")),
                                               float(data.get("confidence", 0.92)),
                                               bool(data.get("location_match", True)),
                                               str(data.get("photo_hash", "demo"))))
        elif path == "/api/reset":
            PARTNERS = core.seed_partners()
            ORDERS = core.seed_orders(PARTNERS)
            BY_ID = {p.id: p for p in PARTNERS}
            self.send_json(core.dashboard(PARTNERS, ORDERS))
        else:
            self.send_json({"error": "not found"}, 404)


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Promise Bond Network</title>
<style>
:root{--bg:#0b1020;--panel:#141b33;--panel2:#1a2342;--text:#eef1ff;--muted:#9aa6c7;--accent:#37e0a0;--warn:#ffb84d;--bad:#ff6b7a;--line:#27315c}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:radial-gradient(1000px 500px at 80% -10%,#1d2a5e,transparent),var(--bg);color:var(--text)}
.wrap{max-width:1180px;margin:0 auto;padding:28px 18px 60px}
.badge{display:inline-block;padding:5px 12px;border:1px solid var(--accent);color:var(--accent);border-radius:999px;font-size:12px;letter-spacing:.12em;text-transform:uppercase}
h1{font-size:44px;line-height:1.05;margin:14px 0 8px}h1 span{color:var(--accent)}
.sub{color:var(--muted);font-size:18px;max-width:820px;line-height:1.5}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:24px 0}
.card{background:linear-gradient(160deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:16px;padding:16px}
.card b{font-size:30px;display:block}.card span{color:var(--muted);font-size:13px}
.grid{display:grid;grid-template-columns:1.6fr 1fr;gap:16px}@media(max-width:900px){.grid{grid-template-columns:1fr}h1{font-size:32px}}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:18px;margin-bottom:16px}
.panel h2{margin:0 0 6px;font-size:20px}.panel p{color:var(--muted);line-height:1.5}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:9px 6px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:600}.risk{font-weight:800}.critical{color:var(--bad)}.at_risk{color:var(--warn)}.healthy{color:var(--accent)}
button{background:var(--accent);color:#06251a;border:0;border-radius:10px;padding:9px 14px;font-weight:700;cursor:pointer;margin:4px 4px 4px 0}
button.ghost{background:transparent;color:var(--accent);border:1px solid var(--accent)}
pre{background:#0a0f22;border:1px solid var(--line);border-radius:12px;padding:14px;overflow:auto;font-size:13px;line-height:1.5;white-space:pre-wrap}
.pill{display:inline-block;padding:3px 9px;border-radius:999px;background:#22305f;font-size:12px;margin:2px}
footer{color:var(--muted);font-size:13px;margin-top:26px;line-height:1.6}
</style></head><body><div class="wrap">
<span class="badge">Independent prototype · Synthetic data</span>
<h1>Competitors sell visibility.<br><span>GO-GENIE can guarantee the promise.</span></h1>
<p class="sub">Promise Bond Network predicts a broken delivery promise, verifies every handoff, recovers before the merchant hears from the customer, and compensates automatically if it still breaks. Partners back every job with reputation and bond. Evidence decides. No support ticket. No argument.</p>
<div class="cards" id="cards"></div>
<div class="grid"><div>
<div class="panel"><h2>Promise control tower</h2><p>Highest risk first. Click recover or settle on any order. Watch bond, credit and reputation move.</p>
<button onclick="resetDemo()">Reset demo</button><button class="ghost" onclick="runEval()">Run synthetic backtest</button>
<table><thead><tr><th>Order</th><th>Risk</th><th>Why</th><th>Recovery</th><th>Action</th></tr></thead><tbody id="orders"></tbody></table></div>
<div class="panel"><h2>Partner bond board</h2><p>Good partners earn more volume and faster payment. Bad partners lose ranking and bond.</p><div id="partners"></div></div>
</div><div>
<div class="panel"><h2>AI capacity negotiation</h2><p>Merchant, warehouse, courier and gig agents bid on price, ETA, carbon and reliability. Winner commits. Payment held until verified delivery.</p>
<button onclick="act('/api/negotiate')">Negotiate top-risk order</button><pre id="out">Pick an action. Results appear here.</pre></div>
<div class="panel"><h2>More AI modules</h2>
<button onclick="get('/api/onboarding')">Merchant onboarding autopilot</button>
<button onclick="get('/api/cross-border')">Cross-border readiness</button>
<button onclick="act('/api/support')">Support copilot</button>
<button onclick="act('/api/allocate')">Best partner allocation</button>
<button onclick="verify()">Verify delivery handoff</button>
<p>Onboarding cleans messy catalogs. Cross-border checker stops border rejection. Support answers with evidence. Allocation picks best kept-promise partner, not cheapest. Carbon ledger is audit-ready per order.</p></div>
<div class="panel"><h2>Why this wins</h2><p>Janio, Locad, Anchanto and Zyllem sell tracking, routing, warehouse and exception tools. None publicly sells a partner-bonded, AI-verified, automatically compensated delivery promise across an asset-light network. That trust layer is GO-GENIE's edge.</p>
<span class="pill">Predict</span><span class="pill">Verify</span><span class="pill">Recover</span><span class="pill">Compensate</span><span class="pill">Learn</span></div>
</div></div>
<footer>Built by Ashish Rathnakar Shetty as an independent concept prototype. Synthetic orders and partners only. No real GO-GENIE data, systems or branding. Backtest numbers are simulation with stated assumptions, to be replaced by a real pilot on GO-GENIE exceptions.</footer>
</div><script>
let topOrder=null;
const out=document.getElementById('out');
function show(x){out.textContent=typeof x==='string'?x:JSON.stringify(x,null,2)}
async function get(u){show(await (await fetch(u)).json())}
async function act(u){const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({order_id:topOrder})});show(await r.json())}
async function verify(){const r=await fetch('/api/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({checkpoint:'delivered',proof:'photo',confidence:.93,location_match:true})});show(await r.json())}
async function runEval(){get('/api/evaluate')}
async function orderAct(u,id){const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({order_id:id})});const d=await r.json();show(d);render(d.dashboard)}
async function resetDemo(){const r=await fetch('/api/reset',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});render(await r.json());show('Demo reset.')}
function render(d){const s=d.summary;topOrder=d.orders[0].id;
document.getElementById('cards').innerHTML=[['Orders protected',s.total_orders],['Critical promises',s.critical],['At risk',s.at_risk],['Bond pool SGD',s.bond_pool_sgd.toLocaleString()],['Merchant credits SGD',s.merchant_credits_sgd],['Average risk',Math.round(s.avg_risk*100)+'%']].map(x=>`<div class="card"><b>${x[1]}</b><span>${x[0]}</span></div>`).join('');
document.getElementById('orders').innerHTML=d.orders.slice(0,12).map(o=>`<tr><td><b>${o.id}</b><br>${o.merchant}<br>${o.zone} · ${o.partner_name}<br>SLA ${o.sla_minutes_left} min · ${o.status}</td><td class="risk ${o.risk.level}">${Math.round(o.risk.score*100)}%<br>${o.risk.level}</td><td>${o.risk.drivers.map(x=>x.name).join('<br>')}<br>Carbon ${o.carbon.emissions_kg_co2e} kg</td><td>${o.recovery}</td><td><button onclick="orderAct('/api/recover','${o.id}')">Recover</button><button class="ghost" onclick="orderAct('/api/settle','${o.id}')">Settle</button></td></tr>`).join('');
document.getElementById('partners').innerHTML='<table><thead><tr><th>Partner</th><th>Kept promise</th><th>Load</th><th>Bond SGD</th></tr></thead><tbody>'+d.partners.map(p=>`<tr><td><b>${p.name}</b><br>${p.kind} · ${p.zone}</td><td>${Math.round(p.reliability*100)}%</td><td>${p.load}/${p.capacity}</td><td>${p.bond_sgd.toLocaleString()}</td></tr>`).join('')+'</tbody></table>'}
fetch('/api/dashboard').then(r=>r.json()).then(render);
</script></body></html>"""

if __name__ == "__main__":
    print("Promise Bond Network demo: http://127.0.0.1:8791")
    ThreadingHTTPServer(("127.0.0.1", 8791), Handler).serve_forever()
