from demand_radar.decisions import ActionKind, PlannedAction
from demand_radar.execution.flows import Product, email_for, render_html


def action(kind):
    return PlannedAction(kind=kind, sku="A", title="t", rationale="r", params={"as_of": "x"})


DRESS = Product("SKU-1001", "Seraphine Wrap Dress in Bordeaux", 248.0, "https://img/1001.svg")


def test_every_audience_action_has_an_email_and_others_do_not():
    with_audience = {
        ActionKind.REDIRECT_TO_SUBSTITUTES,
        ActionKind.VIP_EARLY_ACCESS,
        ActionKind.OPEN_PREORDERS,
        ActionKind.BOOST_VIEWERS,
    }
    for kind in ActionKind:
        assert (email_for(action(kind), DRESS) is not None) == (kind in with_audience)


def test_substitute_email_shows_the_substitutes_not_the_sold_out_product():
    sub = Product("SKU-1011", "Audrey Sheath Dress in Onyx", 218.0)
    email = email_for(action(ActionKind.REDIRECT_TO_SUBSTITUTES), DRESS, [sub])
    assert email.products == (sub,)
    html = render_html(email)
    assert "Audrey Sheath Dress in Onyx" in html and "$218" in html
    assert "/products/sku-1011" in html


def test_html_escapes_product_text_and_keeps_klaviyo_tags():
    odd = Product("SKU-9", 'Blazer <b>"tall"</b>', 200.0)
    html = render_html(email_for(action(ActionKind.BOOST_VIEWERS), odd))
    assert "<b>" not in html and "&lt;b&gt;" in html
    assert "{{ first_name|default:'there' }}" in html
    assert "{% unsubscribe %}" in html
