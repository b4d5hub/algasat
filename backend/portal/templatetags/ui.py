from django import template
from django.utils.formats import number_format

from portal.ui import tr

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, key, **values):
    return tr(context.get("lang", "fr"), key, **values)


@register.filter
def percent(value):
    return f"{value:.0%}" if isinstance(value, (int, float)) else "—"


@register.filter
def decimal(value):
    return number_format(value, decimal_pos=1, use_l10n=True) if isinstance(value, (int, float)) else "—"



@register.filter
def money(value):
    return f"{int(value):,}".replace(",", "\u202f")
