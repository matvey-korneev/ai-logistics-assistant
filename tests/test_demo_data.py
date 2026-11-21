from logistics_assistant.demo_data import generate_demo_data


def test_demo_data_is_reproducible_and_has_requested_scale() -> None:
    first = generate_demo_data(as_of="2026-11-21")
    second = generate_demo_data(as_of="2026-11-21")
    assert len(first) == 750
    assert first.equals(second)
    assert first["order_id"].is_unique
    delivered = first.loc[first["status"].eq("Delivered")]
    assert delivered["actual_delivery_at"].le("2026-11-21").all()
