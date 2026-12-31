"""Parse explicitly labelled fixed USD charges, never a balancing difference."""
from decimal import Decimal
import re

NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?"
LABEL = (
    r"(?:(?:set[ -]?up|service|processing|installation|convenience|administrative|"
    r"admin|fuel|packaging|environmental|booking|maintenance) (?:fee|charge|surcharge)"
    r"|(?:shipping(?: (?:and|&) handling)?|delivery|handling|freight|postage)"
    r"(?: (?:cost|fee|charge|surcharge))?|surcharge)"
)
FIXED = re.compile(rf"(?P<label>{LABEL})(?: *[:–—] *| +)(?:USD *)?\$? *(?P<value>{NUMBER})(?: +USD)?", re.I)
ADJUSTMENT = re.compile(
    r"^(?:[\w&-]+ +){0,4}(?:fees?|charges?|surcharges?|freight|shipping|delivery|"
    r"handling|discount|credit|rebate|postage)\b", re.I
)


def fixed_charge(line):
    match = FIXED.fullmatch(line)
    if not match:
        return None
    value = Decimal(match['value'].replace(',', ''))
    return match['label'], format(value, '.2f')
