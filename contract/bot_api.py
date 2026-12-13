"""Contract v1.0: the functions your bot.py must expose.

This file is documentation with type hints; it is not imported by your bot.
check_contract.py checks that your bot.py has these names and returns these types.

────────────────────────────── Phase 1 ──────────────────────────────
    def parse_order(text: str, user: str) -> OrderLine | None

  One complete order message in, one OrderLine out.
  Return None when the message is not an order you can make
  (for example a drink that is not on the menu). Never guess an item.

  Example:
    parse_order("我要一杯四季春青茶 大杯 半糖少冰", "Amy")
    -> OrderLine(person="Amy", item_id="TE03", size="L", sugar="半糖",
                 ice="少冰", qty=1, price=45)

────────────────────────────── Phase 2 ──────────────────────────────
    def new_state() -> object
    def handle(event: Event, state) -> tuple[object, list[Reply]]
    def export_table(state) -> list[OrderLine]

  score.py calls new_state() once per event log, then handle() for every event in time order
  (including the events after /結單), then export_table() once at the end.
  state can be anything you design; score.py never looks inside it.

  handle(event, state):
    - event.type is "text" | "audio" | "image" | "sticker"; for audio and image, event.file is the
      path of the media file (score.py passes an absolute path; your LINE adapter downloads it).
    - The same event can arrive twice (LINE redelivery, same event.id): count it once.
    - Return every message you send as a Reply. to_event = event.id, user = who it is for.
      kind = "clarify" for a question that asks someone to complete or fix their order,
             "summary" for the /結單 table, "confirm" for "got it" messages, "other" for the rest.
      Returning no replies is fine (a sticker, chatter).

  export_table(state):
    - The final table: one OrderLine per (person, drink); qty > 1 for several identical cups.
    - Orders sent after /結單 are not in it.
    - A drink whose question was never answered: status="待確認", unknown fields None.

  Example (contract/examples/example.jsonl -> example_expected.json):
    e01 Amy  "我要四季春 中杯 微糖去冰"  -> Reply(kind="confirm")
    e02 小陳 "+1"                        -> Reply(kind="confirm")
    e03 Ben  "珍奶"                      -> Reply(kind="clarify", user="Ben")
    e04 Kevin sticker                    -> no reply
    e05 Amy  "/結單"                     -> Reply(kind="summary")
    export_table -> Amy TE03 M 微糖 去冰 40 / 小陳 TE03 M 微糖 去冰 40 /
                    Ben CH02 None None None price None status "待確認"

  Model calls: wrap them with contract.llm_cache.cached(...) so CI can replay them (see that file).
"""
from .types import OrderLine, Event, Reply  # noqa: F401  (names used in the docs above)
