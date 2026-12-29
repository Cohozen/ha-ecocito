"""Invoice of an Ecocito account."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Invoice:
    """Amount of an invoice in euros, with the billed period as the portal names it.

    The invoice number and id are left out on purpose: they are personal data.
    """

    amount: Decimal
    period: str
