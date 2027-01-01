"""Property tests for localized prices and successful alert deliveries."""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from price_alerts.models import FetchResult, Item
from price_alerts.parse_price import parse_price
from price_alerts.rules import apply_sent, evaluate
from price_alerts.state import ItemState


@settings(max_examples=1000)
@given(cents=st.integers(min_value=0, max_value=99_999_999_999))
def test_localized_prices_round_trip(cents):
    amount = Decimal(cents).scaleb(-2)
    whole, fraction = f"{amount:,.2f}".split(".")
    assert parse_price(f"${whole}.{fraction}") == (amount, "USD")
    assert parse_price(f"{whole.replace(',', '.')},{fraction} €") == (amount, "EUR")
    assert parse_price(f"{whole.replace(',', '\u202f')},{fraction} zł") == (amount, "PLN")
    assert parse_price(f"CHF {whole.replace(',', '’')}.{fraction}") == (amount, "CHF")


# Include missing observations and the exact threshold alongside both sides.
observation = st.sampled_from([
    (price, stock)
    for price in (None, 99, 100, 101)
    for stock in (None, False, True)
    if price is not None or stock is not None
])


@settings(max_examples=1000)
@given(history=st.lists(observation, min_size=1, max_size=40))
def test_delivered_alerts_only_repeat_after_reset(history):
    item = Item(name="Widget", url="https://shop.example/widget", target_price=Decimal(100))
    state = ItemState()
    last_price = last_stock = None

    for price, stock in history:
        result = FetchResult(
            ok=True,
            price=Decimal(price) if price is not None else None,
            currency="USD",
            in_stock=stock,
            source="json-ld",
        )
        expected = []
        if price is not None:
            if price <= 100 and (last_price is None or last_price > 100):
                expected.append("price_below")
            last_price = price
        if stock is not None:
            if stock and last_stock is False:
                expected.append("back_in_stock")
            last_stock = stock

        evaluation = evaluate(item, state, result)
        assert sorted(a.kind for a in evaluation.alerts) == sorted(expected)
        state = evaluation.state
        for alert in evaluation.alerts:
            state = apply_sent(state, alert)
