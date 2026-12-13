"""Contract v1.0: the types that cross the boundary between your bot and score.py.

Copy this folder into your repo unchanged. score.py and check_contract.py import it.
Your own internal types (operations, state, ports) are yours to design: they are not here.
"""
from dataclasses import dataclass, field
from typing import Optional

CONTRACT_VERSION = "1.0"


@dataclass
class OrderLine:
    """One drink in the final order table.

    item_id, size, sugar, ice must be values from menu.json:
      item_id -> items[].id      size -> "M" or "L"
      sugar   -> sugar_levels    ice  -> ice_levels
    price is the total for this line (unit price x qty), computed by code from menu.json.
    status: "ok", or "待確認" (Phase 2: a question that was never answered).
      A 待確認 line leaves the unknown fields as None (never guess them);
      price is None when the size is unknown.
    """
    person: str
    item_id: str
    size: Optional[str]
    sugar: Optional[str]
    ice: Optional[str]
    qty: int = 1
    price: Optional[int] = 0
    toppings: list = field(default_factory=list)
    status: str = "ok"


@dataclass
class Event:
    """Phase 2: one LINE message, exactly the fields of one line of an event log."""
    id: str
    ts: str
    user: str
    type: str                     # "text" | "audio" | "image" | "sticker"
    text: Optional[str] = None
    file: Optional[str] = None    # path to the media file for audio / image


@dataclass
class Reply:
    """Phase 2: one message the bot sends to the group.

    kind tells score.py what the message is for; it never guesses from the text.
    """
    to_event: str                 # Event.id this reply answers
    user: str                     # who it is addressed to
    text: str
    kind: str = "other"           # "confirm" | "clarify" | "summary" | "other"
