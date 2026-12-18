"""Draft Klaviyo flows that message an action's audience.

Every action that builds a list also gets a flow triggered by joining that list,
with one email written for the product. Flows are created as drafts: the
merchant reviews the email in Klaviyo and turns the flow on, so nothing reaches
a shopper without a person's say-so.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Any

from demand_radar.data.klaviyo_seed import STORE_URL
from demand_radar.decisions.actions import ActionKind, PlannedAction

STORE_NAME = "Monday's Best"


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: float | None = None
    image_url: str | None = None

    @property
    def url(self) -> str:
        return f"{STORE_URL}/products/{self.sku.lower()}"


@dataclass(frozen=True)
class FlowEmail:
    subject: str
    preview: str
    heading: str
    body: str
    button: str
    products: tuple[Product, ...]  # what the email shows, in order


def email_for(
    action: PlannedAction, product: Product, substitutes: list[Product] | None = None
) -> FlowEmail | None:
    """The email an action's audience gets, or None if the action messages no one."""
    name = product.name
    if action.kind is ActionKind.REDIRECT_TO_SUBSTITUTES:
        picks = tuple(substitutes or ()) or (product,)
        return FlowEmail(
            # Framed as recommendations, not scarcity: the goal is to move
            # interest to products with stock, not to rush the last few units.
            subject=f"Since you liked the {name}, we think you'll love these",
            preview="A few picks in the same spirit, ready to ship.",
            heading="Picked for you",
            body=(
                f"You had your eye on the {name}, so we found a few pieces we think "
                "you'll like just as much. Same cut and polish, in stock now."
            ),
            button="See your picks",
            products=picks,
        )
    if action.kind is ActionKind.VIP_EARLY_ACCESS:
        return FlowEmail(
            subject=f"Early access for you: the {name}",
            preview="We set a few aside for our best customers before it sells out.",
            heading="We saved you one",
            body=(
                f"The {name} is running low, so we've set a few aside for our best customers "
                "before they go to everyone else."
            ),
            button="Claim yours",
            products=(product,),
        )
    if action.kind is ActionKind.OPEN_PREORDERS:
        return FlowEmail(
            subject=f"The {name} is back on the way. Pre-order yours",
            preview="You asked to hear first. Reserve one from the next delivery.",
            heading="You asked, it's coming back",
            body=(
                f"The {name} sold out, but more are on the way. Pre-order now and "
                "yours ships first from the next delivery."
            ),
            button="Pre-order now",
            products=(product,),
        )
    if action.kind is ActionKind.BOOST_VIEWERS:
        return FlowEmail(
            subject=f"Still thinking about the {name}?",
            preview="It's in stock in every size, and it goes with everything.",
            heading="Still on your mind?",
            body=(
                f"The {name} is in stock in every size right now. "
                "It works from the morning meeting to dinner after."
            ),
            button="Take another look",
            products=(product,),
        )
    return None


def render_html(email: FlowEmail) -> str:
    """A plain, table-based email: renders in every client, no external CSS."""
    cards = "".join(_card(p) for p in email.products)
    return f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#f6f0ea;font-family:Georgia,serif;color:#2b2522">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">
<tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="560" cellpadding="0" cellspacing="0"
  style="max-width:560px;background:#ffffff;border-radius:16px">
<tr><td style="padding:28px 32px 0;font-size:13px;letter-spacing:3px;text-transform:uppercase">
{escape(STORE_NAME)}</td></tr>
<tr><td style="padding:20px 32px 0;font-size:26px;line-height:1.25">
{escape(email.heading)}</td></tr>
<tr><td style="padding:12px 32px 0;font-family:Helvetica,Arial,sans-serif;font-size:15px;
  line-height:1.55">Hi {{{{ first_name|default:'there' }}}},<br>{escape(email.body)}</td></tr>
<tr><td style="padding:20px 32px 0">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cards}</tr></table>
</td></tr>
<tr><td align="center" style="padding:24px 32px 32px">
<a href="{escape(email.products[0].url)}" style="display:inline-block;background:#2b2522;
  color:#ffffff;text-decoration:none;font-family:Helvetica,Arial,sans-serif;font-size:15px;
  padding:12px 28px;border-radius:999px">{escape(email.button)}</a>
</td></tr>
</table>
<p style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#7a706a">
{{% unsubscribe %}}</p>
</td></tr>
</table>
</body>
</html>"""


def _card(p: Product) -> str:
    image = (
        f'<img src="{escape(p.image_url)}" alt="{escape(p.name)}" width="140" '
        'style="display:block;margin:0 auto 8px;border-radius:12px">'
        if p.image_url
        else ""
    )
    price = f"<br>${p.price:,.0f}" if p.price is not None else ""
    return (
        '<td align="center" valign="top" style="padding:8px;font-family:Helvetica,Arial,'
        f'sans-serif;font-size:14px">{image}<a href="{escape(p.url)}" '
        f'style="color:#2b2522">{escape(p.name)}</a>{price}</td>'
    )


def flow_definition(list_id: str, template_id: str, email: FlowEmail, name: str) -> dict[str, Any]:
    """A list-triggered flow with one draft email, in Klaviyo's create-flow shape.

    New actions are named by ``temporary_id``; Klaviyo assigns real ids on create.
    """
    return {
        "triggers": [{"type": "list", "id": list_id}],
        "profile_filter": None,
        "entry_action_id": "email",
        "actions": [
            {
                "temporary_id": "email",
                "type": "send-email",
                "links": {"next": None},
                "data": {
                    "status": "draft",
                    "message": {
                        "name": name,
                        "subject_line": email.subject,
                        "preview_text": email.preview,
                        "template_id": template_id,
                        "smart_sending_enabled": True,
                        "transactional": False,
                    },
                },
            }
        ],
    }
