"""
LINE Webhook server for the 50嵐 ordering bot.

檔案位置：與 bot.py、menu.json、.env 放在同一個資料夾。
啟動方式：python server.py

注意：
1. 本版本以記憶體保存各群組 state；伺服器重啟後訂單狀態會清空。
2. 不修改 bot.py 或 contract。
3. LINE Webhook 只處理文字訊息。
"""

import os
import logging
from types import SimpleNamespace

from dotenv import load_dotenv
from flask import Flask, abort, request

from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    ApiClient,
    Configuration,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent

from bot import handle, new_state


# --------------------------------------------------
# 1. 載入環境變數
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")

if not LINE_CHANNEL_ACCESS_TOKEN:
    raise RuntimeError(
        "找不到 LINE_CHANNEL_ACCESS_TOKEN，請確認 .env 是否設定。"
    )

if not LINE_CHANNEL_SECRET:
    raise RuntimeError(
        "找不到 LINE_CHANNEL_SECRET，請確認 .env 是否設定。"
    )


# --------------------------------------------------
# 2. 初始化 Flask 與 LINE Bot SDK
# --------------------------------------------------

app = Flask(__name__)

configuration = Configuration(
    access_token=LINE_CHANNEL_ACCESS_TOKEN
)

handler = WebhookHandler(LINE_CHANNEL_SECRET)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# --------------------------------------------------
# 3. 每個 LINE 群組各自保存一份 state
# --------------------------------------------------

GROUP_STATES = {}


def get_conversation_id(source):
    """
    取得對話識別碼。

    群組：使用 group_id。
    多人聊天室：使用 room_id。
    一對一：使用 user_id。

    不同群組不會共用同一份訂單 state。
    """
    group_id = getattr(source, "group_id", None)
    room_id = getattr(source, "room_id", None)
    user_id = getattr(source, "user_id", None)

    if group_id:
        return f"group:{group_id}"

    if room_id:
        return f"room:{room_id}"

    if user_id:
        return f"user:{user_id}"

    return None


def get_group_state(conversation_id):
    """取得既有 state；第一次收到訊息時建立新的 state。"""
    if conversation_id not in GROUP_STATES:
        GROUP_STATES[conversation_id] = new_state()

    return GROUP_STATES[conversation_id]


# --------------------------------------------------
# 4. LINE Webhook 入口
# --------------------------------------------------

@app.route("/", methods=["GET"])
def home():
    return "50嵐 LINE Bot server is running."


@app.route("/callback", methods=["POST"])
def callback():
    """
    LINE Platform 會將訊息事件 POST 到這個網址。
    先驗證 X-Line-Signature，再交給 WebhookHandler。
    """
    signature = request.headers.get("X-Line-Signature")

    if not signature:
        abort(400, description="Missing X-Line-Signature")

    body = request.get_data(as_text=True)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        logger.warning("LINE webhook signature verification failed.")
        abort(400)

    return "OK", 200


# --------------------------------------------------
# 5. 處理 LINE 文字訊息
# --------------------------------------------------

@handler.add(MessageEvent, message=TextMessageContent)
def on_text_message(event):
    source = event.source
    conversation_id = get_conversation_id(source)

    # 無法辨識訊息來源時，不處理。
    if not conversation_id:
        logger.warning("Cannot determine conversation ID.")
        return

    user_id = getattr(source, "user_id", None)

    # 目前先使用 LINE userId 作為使用者識別名稱。
    # 後續可以再串接 LINE Profile API，顯示使用者暱稱。
    user_name = user_id or "LINE使用者"

    # 建立 bot.py 所需要的事件格式。
    # bot.py 讀取 event.id、event.user、event.type、event.text。
    bot_event_id = (
        getattr(event, "webhook_event_id", None)
        or getattr(event.message, "id", None)
    )

    if not bot_event_id:
        logger.warning("Cannot determine LINE event ID.")
        return

    bot_event = SimpleNamespace(
        id=bot_event_id,
        user=user_name,
        type="text",
        text=event.message.text,
    )

    # 取得該群組專屬的 state。
    state = get_group_state(conversation_id)

    try:
        # 呼叫既有的點餐核心，不在 server.py 重寫點餐邏輯。
        state, replies = handle(bot_event, state)

        # 保存更新後的 state。
        GROUP_STATES[conversation_id] = state

    except Exception:
        logger.exception("Error while processing LINE message.")
        send_line_reply(
            event.reply_token,
            ["系統處理訊息時發生錯誤，請稍後再試。"],
        )
        return

    # 將 bot.py 回傳的 Reply 轉成 LINE 文字訊息。
    reply_texts = []

    for reply in replies:
        text = getattr(reply, "text", None)
        if text:
            reply_texts.append(str(text))

    if reply_texts:
        send_line_reply(event.reply_token, reply_texts)


# --------------------------------------------------
# 6. 將 bot.py 的回覆送回 LINE
# --------------------------------------------------

def send_line_reply(reply_token, texts):
    """
    使用 LINE Reply API 回覆訊息。
    LINE 一次 Reply 最多可傳送 5 則訊息；
    超過時先合併成一則，避免超出限制。
    """
    if not texts:
        return

    if len(texts) > 5:
        texts = ["\n\n".join(texts)]

    messages = [
        TextMessage(text=text[:5000])
        for text in texts
    ]

    try:
        with ApiClient(configuration) as api_client:
            line_api = MessagingApi(api_client)

            line_api.reply_message(
                ReplyMessageRequest(
                    reply_token=reply_token,
                    messages=messages,
                )
            )

    except Exception:
        logger.exception("Failed to send LINE reply.")


# --------------------------------------------------
# 7. 啟動伺服器
# --------------------------------------------------

if __name__ == "__main__":
    # 本機開發測試使用。正式部署時應使用正式 WSGI server。
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=False,
    )
