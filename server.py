
"""
LINE Webhook server for the 50嵐 ordering bot.

使用 PostgreSQL 保存各聊天室 state。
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
from database import init_db, load_state, save_state


# --------------------------------------------------
# 1. 載入環境變數
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")

if not LINE_CHANNEL_ACCESS_TOKEN:
    raise RuntimeError("找不到 LINE_CHANNEL_ACCESS_TOKEN")

if not LINE_CHANNEL_SECRET:
    raise RuntimeError("找不到 LINE_CHANNEL_SECRET")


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
# 3. 初始化 PostgreSQL
# --------------------------------------------------

init_db()
logger.info("PostgreSQL database is ready.")


def get_conversation_id(source):
    """
    取得對話識別碼。

    群組：使用 group_id。
    多人聊天室：使用 room_id。
    一對一：使用 user_id。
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


# --------------------------------------------------
# 4. LINE Webhook 入口
# --------------------------------------------------

@app.route("/", methods=["GET"])
def home():
    return "50嵐 LINE Bot server is running."


@app.route("/callback", methods=["POST"])
def callback():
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

    if not conversation_id:
        logger.warning("Cannot determine conversation ID.")
        return

    user_id = getattr(source, "user_id", None)
    user_name = user_id or "LINE使用者"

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

    try:
        # ① 從 PostgreSQL 讀取聊天室 state
        state = load_state(conversation_id)

        # ② 如果是第一次使用，建立新的 state
        if state is None:
            state = new_state()
            logger.info(
                "Created new state: %s",
                conversation_id,
            )

        # ③ 呼叫原本的點餐核心
        state, replies = handle(bot_event, state)

        # ④ 將最新 state 寫回 PostgreSQL
        save_state(conversation_id, state)

    except Exception:
        logger.exception("Error while processing LINE message.")

        send_line_reply(
            event.reply_token,
            ["系統處理訊息時發生錯誤，請稍後再試。"],
        )
        return

    # 將 bot.py 的 Reply 轉成 LINE 文字訊息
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
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=False,
    )
