import core


def setup():
    partners = core.seed_partners()
    orders = core.seed_orders(partners)
    return partners, orders, {p.id: p for p in partners}


def test_risk_levels_and_drivers():
    partners, orders, by_id = setup()
    for order in orders:
        risk = core.risk_score(order, by_id[order.partner_id])
        assert 0 <= risk["score"] <= 0.99
        assert risk["level"] in ("healthy", "at_risk", "critical")
        assert len(risk["drivers"]) == 3


def test_allocation_never_picks_warehouse_or_excluded():
    partners, orders, by_id = setup()
    result = core.allocate_partner(orders[0], partners, exclude={orders[0].partner_id})
    assert result["partner"]["kind"] in ("courier", "gig")
    assert result["partner"]["id"] != orders[0].partner_id
    assert 0 < result["sla_probability"] <= 1


def test_handoff_verification():
    good = core.verify_handoff("delivered", "photo", 0.93, True)
    bad = core.verify_handoff("delivered", "scan", 0.93, True)
    weak = core.verify_handoff("delivered", "photo", 0.60, True)
    assert good["verified"] is True
    assert bad["verified"] is False
    assert weak["verified"] is False


def test_breach_pays_credit_and_slashes_bond():
    partners, orders, by_id = setup()
    order = orders[0]
    order.sla_minutes_left = -30
    partner = by_id[order.partner_id]
    bond_before = partner.bond_sgd
    result = core.settle_promise(order, partner)
    assert result["outcome"] == "promise_breached"
    assert result["merchant_credit_sgd"] > 0
    assert partner.bond_sgd < bond_before
    assert order.status == "compensated"


def test_kept_promise_pays_partner():
    partners, orders, by_id = setup()
    order = orders[0]
    order.sla_minutes_left = 240
    order.pick_delay_min = 0
    order.scan_gap_min = 2
    order.address_quality = 0.99
    partner = by_id[order.partner_id]
    partner.reliability = 0.99
    partner.load = 10
    result = core.settle_promise(order, partner)
    assert result["outcome"] == "promise_kept"
    assert result["partner_paid_sgd"] > 0


def test_negotiation_winner_and_contract():
    partners, orders, by_id = setup()
    result = core.negotiate_capacity(orders[0], partners)
    assert result["winner"]["utility"] == max(b["utility"] for b in result["bids"])
    assert "Payment held" in result["contract"]


def test_onboarding_flags_duplicates_and_estimates():
    rows = [
        {"sku": "kb 01", "name": "serum set", "weight": "0.4", "dims": "1x1x1"},
        {"sku": "KB-01", "name": "serum set", "weight": "", "dims": ""},
    ]
    result = core.onboarding_autopilot(rows)
    assert result["needs_human"] >= 1
    assert any("duplicate" in flag for issue in result["issues"] for flag in issue["flags"])


def test_cross_border_checker():
    bad = core.cross_border_check({"invoice_sku": "A", "packing_sku": "B", "invoice_qty": 2, "packing_qty": 1,
                                   "customs_description": "stuff", "declared_value": 0, "destination": "VN", "hs_code": ""})
    good = core.cross_border_check({"invoice_sku": "A", "packing_sku": "A", "invoice_qty": 2, "packing_qty": 2,
                                    "customs_description": "Vitamin C serum 30ml bottles", "declared_value": 100,
                                    "destination": "VN", "hs_code": "3304.99"})
    assert bad["ready"] is False and len(bad["problems"]) >= 4
    assert good["ready"] is True


def test_carbon_and_support_have_evidence():
    partners, orders, by_id = setup()
    partner = by_id[orders[0].partner_id]
    carbon = core.carbon_ledger(orders[0], partner)
    support = core.support_answer(orders[0], partner)
    assert carbon["audit_ready"] is True and carbon["emissions_kg_co2e"] > 0
    assert orders[0].id in support["answer"]


def test_dashboard_and_evaluation_shape():
    partners, orders, by_id = setup()
    dash = core.dashboard(partners, orders)
    assert dash["summary"]["total_orders"] == 36
    assert dash["orders"][0]["risk"]["score"] >= dash["orders"][-1]["risk"]["score"]
    ev = core.evaluate()
    assert ev["bond_network_breaches"] <= ev["watch_only_breaches"]
    assert "Synthetic" in ev["note"]
