"""Promise Bond Network core logic.

Synthetic demo data only. No GO-GENIE branding, no real customer data.
Competitors sell visibility. This system guarantees the promise:
predict failure, verify handoffs, recover early, compensate automatically.
"""
from __future__ import annotations

import hashlib
import math
import random
import re
from dataclasses import dataclass, field, asdict
from typing import Any

ZONES = ["Tampines", "Jurong East", "Woodlands", "Ang Mo Kio", "Bedok", "Clementi", "Yishun", "Geylang"]
MERCHANTS = ["K-Beauty Hub", "Home Living SG", "Pet Pantry", "Urban Threads", "Glow Lab", "Snack Republic", "FitGear Asia", "Bloom Box"]
PRODUCTS = ["serum set", "sneakers", "pet food 3kg", "linen bundle", "vitamin pack", "snack box", "yoga mat", "flower kit"]


@dataclass
class Partner:
    id: str
    name: str
    kind: str  # warehouse, courier, gig
    reliability: float  # 0..1 kept-promise rate
    cost_sgd: float
    carbon_kg: float
    capacity: int
    load: int
    bond_sgd: float
    earnings_today_sgd: float = 0.0
    zone: str = "Tampines"

    @property
    def utilisation(self) -> float:
        return self.load / max(1, self.capacity)


@dataclass
class Order:
    id: str
    merchant: str
    product: str
    zone: str
    sla_minutes_left: int
    pick_delay_min: int
    scan_gap_min: int
    address_quality: float  # 0..1
    partner_id: str
    value_sgd: float
    weight_kg: float
    distance_km: float
    cross_border: bool = False
    status: str = "in_transit"  # in_transit, at_risk, recovered, delivered, breached, compensated
    evidence: list[dict[str, Any]] = field(default_factory=list)
    recovery: str = ""
    credit_sgd: float = 0.0


def seed_partners() -> list[Partner]:
    return [
        Partner("W1", "East Fulfilment Hub", "warehouse", 0.96, 2.10, 0.18, 900, 612, 5000, zone="Tampines"),
        Partner("W2", "West Partner Warehouse", "warehouse", 0.91, 1.80, 0.22, 700, 588, 3500, zone="Jurong East"),
        Partner("W3", "North SME Warehouse", "warehouse", 0.84, 1.45, 0.26, 420, 371, 2000, zone="Woodlands"),
        Partner("C1", "SwiftLine Courier", "courier", 0.95, 4.90, 0.62, 500, 331, 8000, zone="Bedok"),
        Partner("C2", "MetroDrop Express", "courier", 0.90, 4.20, 0.71, 650, 520, 6000, zone="Geylang"),
        Partner("C3", "BudgetParcel Co", "courier", 0.79, 3.10, 0.88, 800, 733, 3000, zone="Yishun"),
        Partner("G1", "Gig Rider Pool East", "gig", 0.93, 5.60, 0.34, 220, 121, 1500, earnings_today_sgd=142.0, zone="Tampines"),
        Partner("G2", "Gig Rider Pool Central", "gig", 0.89, 5.20, 0.38, 260, 188, 1200, earnings_today_sgd=118.0, zone="Ang Mo Kio"),
        Partner("G3", "EV Van Pool", "gig", 0.97, 6.40, 0.12, 140, 63, 2500, earnings_today_sgd=96.0, zone="Clementi"),
    ]


def seed_orders(partners: list[Partner], n: int = 36, seed: int = 20261213) -> list[Order]:
    rng = random.Random(seed)
    couriers = [p for p in partners if p.kind in ("courier", "gig")]
    orders: list[Order] = []
    for i in range(1, n + 1):
        partner = rng.choice(couriers)
        order = Order(
            id=f"GG-{1000 + i}",
            merchant=rng.choice(MERCHANTS),
            product=rng.choice(PRODUCTS),
            zone=rng.choice(ZONES),
            sla_minutes_left=rng.randint(-25, 240),
            pick_delay_min=rng.randint(0, 95),
            scan_gap_min=rng.randint(2, 140),
            address_quality=round(rng.uniform(0.35, 0.99), 2),
            partner_id=partner.id,
            value_sgd=round(rng.uniform(18, 240), 2),
            weight_kg=round(rng.uniform(0.3, 6.5), 2),
            distance_km=round(rng.uniform(3, 34), 1),
            cross_border=(i % 7 == 0),
        )
        order.evidence = [
            {"checkpoint": "order_created", "proof": "api_event", "verified": True, "confidence": 0.99},
            {"checkpoint": "picked", "proof": "barcode_scan", "verified": order.pick_delay_min < 70, "confidence": 0.94 if order.pick_delay_min < 70 else 0.61},
            {"checkpoint": "packed", "proof": "photo", "verified": order.address_quality > 0.5, "confidence": round(0.55 + order.address_quality * 0.44, 2)},
        ]
        orders.append(order)
    return orders


def risk_score(order: Order, partner: Partner) -> dict[str, Any]:
    """Predict promise-break risk with named drivers. 0..1."""
    drivers: list[tuple[str, float]] = []
    sla_pressure = 1.0 if order.sla_minutes_left <= 0 else max(0.0, 1.0 - order.sla_minutes_left / 240.0)
    drivers.append(("SLA clock pressure", sla_pressure * 0.30))
    drivers.append(("pick delay", min(1.0, order.pick_delay_min / 90.0) * 0.18))
    drivers.append(("missing scans", min(1.0, order.scan_gap_min / 120.0) * 0.16))
    drivers.append(("address quality", (1.0 - order.address_quality) * 0.14))
    drivers.append(("partner reliability", (1.0 - partner.reliability) * 0.14))
    drivers.append(("partner overload", max(0.0, partner.utilisation - 0.75) * 0.32))
    if order.cross_border:
        drivers.append(("cross-border documents", 0.05))
    score = min(0.99, sum(v for _, v in drivers))
    level = "critical" if score >= 0.62 else "at_risk" if score >= 0.38 else "healthy"
    top = sorted(drivers, key=lambda x: -x[1])[:3]
    return {"score": round(score, 3), "level": level, "drivers": [{"name": k, "impact": round(v, 3)} for k, v in top]}


def recommend_recovery(order: Order, partner: Partner, partners: list[Partner]) -> dict[str, Any]:
    risk = risk_score(order, partner)
    if risk["level"] == "healthy":
        return {"action": "monitor", "detail": "Promise healthy. Keep verifying handoffs.", "needs_human": False, "risk": risk}
    if order.address_quality < 0.55:
        return {"action": "hold_and_fix_address", "detail": "Hold dispatch, AI messages merchant with corrected address options, verify before courier leaves.", "needs_human": False, "risk": risk}
    if partner.utilisation > 0.88 or partner.reliability < 0.85:
        best = allocate_partner(order, partners, exclude={partner.id})
        return {"action": "reassign_partner", "detail": f"Move to {best['partner']['name']} before SLA breaks. Bond transfers with the job.", "needs_human": True, "risk": risk, "target": best}
    if order.pick_delay_min > 55:
        return {"action": "expedite_pick", "detail": "Warehouse gets priority pick task with photo proof and 15-minute checkpoint.", "needs_human": False, "risk": risk}
    if order.scan_gap_min > 75:
        return {"action": "demand_proof", "detail": "Partner must upload scan or photo proof now. No proof, reputation and bond at risk.", "needs_human": False, "risk": risk}
    return {"action": "notify_merchant_early", "detail": "Tell merchant now with evidence and new ETA. Early truth beats late surprise.", "needs_human": False, "risk": risk}


def allocate_partner(order: Order, partners: list[Partner], exclude: set[str] | None = None) -> dict[str, Any]:
    """Best kept-promise partner, not cheapest partner."""
    exclude = exclude or set()
    scored = []
    for p in partners:
        if p.kind == "warehouse" or p.id in exclude or p.load >= p.capacity:
            continue
        sla_prob = p.reliability * (1.0 - max(0.0, p.utilisation - 0.7) * 0.7)
        fairness = 1.0 - min(1.0, p.earnings_today_sgd / 220.0) if p.kind == "gig" else 0.5
        score = sla_prob * 0.52 + (1.0 - min(1.0, p.cost_sgd / 8.0)) * 0.18 + (1.0 - min(1.0, p.carbon_kg)) * 0.15 + fairness * 0.15
        scored.append((score, sla_prob, p))
    scored.sort(key=lambda x: -x[0])
    score, sla_prob, best = scored[0]
    return {
        "partner": asdict(best),
        "allocation_score": round(score, 3),
        "sla_probability": round(sla_prob, 3),
        "why": f"Highest kept-promise probability ({sla_prob:.0%}), carbon {best.carbon_kg} kg, cost SGD {best.cost_sgd:.2f}, load {best.load}/{best.capacity}.",
        "alternatives": [{"name": p.name, "score": round(s, 3), "sla_probability": round(sp, 3)} for s, sp, p in scored[1:4]],
    }


def verify_handoff(checkpoint: str, proof: str, confidence: float, location_match: bool = True, photo_hash: str = "") -> dict[str, Any]:
    required = {"picked": "barcode_scan", "packed": "photo", "dispatched": "scan", "delivered": "photo"}
    proof_ok = proof == required.get(checkpoint, proof)
    verified = bool(proof_ok and confidence >= 0.80 and location_match)
    digest = hashlib.sha256(f"{checkpoint}:{proof}:{photo_hash}".encode()).hexdigest()[:12]
    return {
        "checkpoint": checkpoint, "proof": proof, "confidence": confidence,
        "location_match": location_match, "verified": verified, "evidence_id": f"EV-{digest}",
        "decision": "accept handoff" if verified else "reject handoff, demand new proof, bond at risk",
    }


def settle_promise(order: Order, partner: Partner) -> dict[str, Any]:
    """Automatic payout or merchant credit. Evidence decides, no support ticket."""
    risk = risk_score(order, partner)
    breached = order.sla_minutes_left < 0 or risk["score"] >= 0.78
    if breached:
        credit = round(min(50.0, max(5.0, order.value_sgd * 0.15)), 2)
        slash = round(min(partner.bond_sgd, credit * 1.5), 2)
        order.status = "compensated"
        order.credit_sgd = credit
        partner.bond_sgd = round(partner.bond_sgd - slash, 2)
        partner.reliability = round(max(0.5, partner.reliability - 0.01), 3)
        return {"outcome": "promise_breached", "merchant_credit_sgd": credit, "bond_slashed_sgd": slash,
                "partner_bond_left_sgd": partner.bond_sgd, "message": "Merchant credited automatically. Partner bond paid. Evidence attached."}
    order.status = "delivered"
    partner.reliability = round(min(0.99, partner.reliability + 0.002), 3)
    partner.earnings_today_sgd = round(partner.earnings_today_sgd + partner.cost_sgd, 2)
    return {"outcome": "promise_kept", "merchant_credit_sgd": 0.0, "bond_slashed_sgd": 0.0,
            "partner_paid_sgd": partner.cost_sgd, "message": "Promise kept. Partner paid fast, reputation rises, more volume next."}


def negotiate_capacity(order: Order, partners: list[Partner]) -> dict[str, Any]:
    """Agent market: warehouse, courier and gig agents bid on price, time, carbon."""
    bids = []
    for p in partners:
        if p.kind == "warehouse" or p.load >= p.capacity:
            continue
        urgency = 1.25 if order.sla_minutes_left < 45 else 1.0
        price = round(p.cost_sgd * urgency * (1.0 + max(0.0, p.utilisation - 0.8)), 2)
        eta = int(35 + order.distance_km * 2.2 + p.utilisation * 45)
        utility = round((p.reliability * 100) - price * 4 - eta * 0.25 - p.carbon_kg * 12, 2)
        bids.append({"agent": f"{p.name} agent", "partner_id": p.id, "price_sgd": price, "eta_min": eta,
                     "carbon_kg": p.carbon_kg, "reliability": p.reliability, "utility": utility})
    bids.sort(key=lambda b: -b["utility"])
    winner = bids[0]
    return {"order_id": order.id, "rounds": 2, "bids": bids[:5], "winner": winner,
            "contract": f"Winner commits ETA {winner['eta_min']} min at SGD {winner['price_sgd']:.2f}. Payment held until verified delivery. Bond backs the promise."}


def onboarding_autopilot(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Clean messy merchant catalog rows. Human confirms only uncertain items."""
    cleaned, issues, seen = [], [], {}
    for idx, row in enumerate(rows, 1):
        name = re.sub(r"\s+", " ", str(row.get("name", "")).strip().title())
        sku = re.sub(r"[^A-Z0-9-]", "", str(row.get("sku", "")).upper().replace(" ", "-")) or f"AUTO-{idx:04d}"
        weight = _num(row.get("weight"))
        dims = str(row.get("dims", "")).strip()
        flags = []
        if not name:
            flags.append("missing product name")
        if sku in seen:
            flags.append(f"duplicate SKU, first seen row {seen[sku]}")
        seen[sku] = idx
        if weight is None:
            weight = _estimate_weight(name)
            flags.append(f"weight estimated {weight} kg, confirm")
        if not dims:
            flags.append("dimensions missing, photo measurement requested")
        confidence = round(max(0.35, 0.98 - 0.18 * len(flags)), 2)
        cleaned.append({"sku": sku, "name": name or "Unnamed product", "weight_kg": weight, "dims": dims or "pending",
                        "fragile": any(w in name.lower() for w in ("glass", "serum", "flower", "ceramic")),
                        "confidence": confidence, "needs_human": confidence < 0.8})
        if flags:
            issues.append({"row": idx, "sku": sku, "flags": flags})
    ready = sum(1 for c in cleaned if not c["needs_human"])
    return {"cleaned": cleaned, "issues": issues, "ready_now": ready, "needs_human": len(cleaned) - ready,
            "message": f"{ready} of {len(cleaned)} products ready now. Human confirms only uncertain items. Onboarding hours, not days."}


def _num(value: Any) -> float | None:
    try:
        return round(float(re.sub(r"[^0-9.]", "", str(value))), 2)
    except (ValueError, TypeError):
        return None


def _estimate_weight(name: str) -> float:
    table = {"serum": 0.4, "sneaker": 1.1, "pet": 3.2, "linen": 1.6, "vitamin": 0.5, "snack": 1.2, "yoga": 1.4, "flower": 0.9}
    for key, weight in table.items():
        if key in name.lower():
            return weight
    return 1.0


def cross_border_check(docs: dict[str, Any]) -> dict[str, Any]:
    """Catch invoice, packing list, label and customs mismatches before dispatch."""
    problems = []
    if docs.get("invoice_sku") != docs.get("packing_sku"):
        problems.append("SKU mismatch: invoice vs packing list")
    if docs.get("invoice_qty") != docs.get("packing_qty"):
        problems.append("quantity mismatch: invoice vs packing list")
    if not str(docs.get("customs_description", "")).strip():
        problems.append("customs description missing")
    if len(str(docs.get("customs_description", ""))) < 12:
        problems.append("customs description too vague for clearance")
    if _num(docs.get("declared_value")) is None or (_num(docs.get("declared_value")) or 0) <= 0:
        problems.append("declared value missing or zero")
    if docs.get("destination") in ("MY", "VN", "KH", "PH") and not docs.get("hs_code"):
        problems.append("HS code missing for destination")
    return {"ready": not problems, "problems": problems,
            "message": "Ready to dispatch." if not problems else "Hold shipment. Fix documents before border rejection."}


def carbon_ledger(order: Order, partner: Partner) -> dict[str, Any]:
    factor = {"courier": 0.21, "gig": 0.11}.get(partner.kind, 0.18)
    kg = round(order.distance_km * factor * (0.7 + order.weight_kg / 8.0), 3)
    return {"order_id": order.id, "emissions_kg_co2e": kg, "distance_km": order.distance_km,
            "vehicle_partner": partner.name, "method": "distance x vehicle factor x load factor",
            "uncertainty": "+/- 18%", "audit_ready": True,
            "note": "Method, inputs and uncertainty shown. Enterprise clients can defend this number."}


def support_answer(order: Order, partner: Partner) -> dict[str, Any]:
    risk = risk_score(order, partner)
    timeline = " -> ".join(f"{e['checkpoint']} ({'verified' if e['verified'] else 'proof weak'})" for e in order.evidence)
    return {"order_id": order.id, "answer": f"{order.id} for {order.merchant}: {timeline}. Current partner {partner.name}. "
            f"Promise risk {risk['score']:.0%} ({risk['level']}). SLA minutes left {order.sla_minutes_left}.",
            "next_action": recommend_recovery(order, partner, [partner])["detail"],
            "draft_to_customer": "Your order is being actively protected. We spotted a risk early and already started recovery. New update within 30 minutes."}


def dashboard(partners: list[Partner], orders: list[Order]) -> dict[str, Any]:
    by_id = {p.id: p for p in partners}
    enriched = []
    for order in orders:
        partner = by_id[order.partner_id]
        risk = risk_score(order, partner)
        enriched.append({**asdict(order), "partner_name": partner.name, "risk": risk,
                         "recovery": recommend_recovery(order, partner, partners)["detail"],
                         "carbon": carbon_ledger(order, partner)})
    enriched.sort(key=lambda o: -o["risk"]["score"])
    critical = sum(1 for o in enriched if o["risk"]["level"] == "critical")
    at_risk = sum(1 for o in enriched if o["risk"]["level"] == "at_risk")
    return {
        "orders": enriched,
        "partners": [asdict(p) | {"utilisation": round(p.utilisation, 2)} for p in partners],
        "summary": {
            "total_orders": len(orders), "critical": critical, "at_risk": at_risk,
            "healthy": len(orders) - critical - at_risk,
            "bond_pool_sgd": round(sum(p.bond_sgd for p in partners), 2),
            "merchant_credits_sgd": round(sum(o.credit_sgd for o in orders), 2),
            "avg_risk": round(sum(o["risk"]["score"] for o in enriched) / max(1, len(enriched)), 3),
        },
    }


def evaluate(seed: int = 7, n: int = 10000) -> dict[str, Any]:
    """Synthetic backtest: does early recovery save promises vs watch-only?"""
    rng = random.Random(seed)
    partners = seed_partners()
    orders = seed_orders(partners, n=n, seed=seed)
    saved = breached_watch = breached_bond = credits = 0
    credits_sgd = 0.0
    for order in orders:
        partner = next(p for p in partners if p.id == order.partner_id)
        risk = risk_score(order, partner)["score"]
        true_fail_prob = min(0.95, risk * 1.05)
        would_fail = rng.random() < true_fail_prob
        if would_fail:
            breached_watch += 1
            recovery_works = rng.random() < 0.68  # early action success, synthetic assumption
            if risk >= 0.38 and recovery_works:
                saved += 1
            else:
                breached_bond += 1
                credits += 1
                credits_sgd += min(50.0, max(5.0, order.value_sgd * 0.15))
    return {"synthetic_orders": n, "watch_only_breaches": breached_watch, "bond_network_breaches": breached_bond,
            "promises_saved": saved, "automatic_credits": credits, "credits_sgd": round(credits_sgd, 2),
            "breach_reduction_pct": round(100 * (1 - breached_bond / max(1, breached_watch)), 1),
            "note": "Synthetic simulation with stated recovery-success assumption. Real pilot must measure on GO-GENIE exceptions."}
