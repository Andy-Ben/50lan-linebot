
import os
import json
import logging

import psycopg
from psycopg.rows import dict_row

from contract import OrderLine


logger = logging.getLogger(__name__)


# --------------------------------------------------
# 1. 資料轉換：Python 物件 <-> JSON
# --------------------------------------------------

def encode_value(value):
    """將 bot.py 的 state 轉成可以存入 JSON 的資料。"""

    if isinstance(value, OrderLine):
        return {
            "__type__": "OrderLine",
            "data": {
                key: encode_value(val)
                for key, val in vars(value).items()
            },
        }

    if isinstance(value, set):
        return {
            "__type__": "set",
            "data": [encode_value(item) for item in value],
        }

    if isinstance(value, dict):
        return {
            "__type__": "dict",
            "data": [
                [encode_value(key), encode_value(val)]
                for key, val in value.items()
            ],
        }

    if isinstance(value, list):
        return [encode_value(item) for item in value]

    return value


def decode_value(value):
    """將資料庫讀出的 JSON 還原成 Python 物件。"""

    if isinstance(value, list):
        return [decode_value(item) for item in value]

    if not isinstance(value, dict):
        return value

    value_type = value.get("__type__")

    if value_type == "OrderLine":
        data = {
            key: decode_value(val)
            for key, val in value["data"].items()
        }
        return OrderLine(**data)

    if value_type == "set":
        return {
            decode_value(item)
            for item in value["data"]
        }

    if value_type == "dict":
        return {
            decode_value(key): decode_value(val)
            for key, val in value["data"]
        }

    return {
        key: decode_value(val)
        for key, val in value.items()
    }


# --------------------------------------------------
# 2. 資料庫連線
# --------------------------------------------------

def get_connection():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("找不到 DATABASE_URL")

    return psycopg.connect(
        database_url,
        row_factory=dict_row,
    )


# --------------------------------------------------
# 3. 建立資料表
# --------------------------------------------------

def init_db():
    """建立聊天室 state 資料表；已存在就不重複建立。"""

    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversation_states (
                conversation_id TEXT PRIMARY KEY,
                state JSONB NOT NULL,
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)

    logger.info("PostgreSQL table initialized.")


# --------------------------------------------------
# 4. 讀取聊天室狀態
# --------------------------------------------------

def load_state(conversation_id):
    """讀取指定聊天室的 state；不存在就回傳 None。"""

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT state
            FROM conversation_states
            WHERE conversation_id = %s
            """,
            (conversation_id,),
        ).fetchone()

    if row is None:
        return None

    return decode_value(row["state"])


# --------------------------------------------------
# 5. 保存聊天室狀態
# --------------------------------------------------

def save_state(conversation_id, state):
    """新增或更新聊天室的 state。"""

    encoded_state = encode_value(state)

    state_json = json.dumps(
        encoded_state,
        ensure_ascii=False,
    )

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO conversation_states
                (conversation_id, state, updated_at)
            VALUES (%s, %s::jsonb, NOW())
            ON CONFLICT (conversation_id)
            DO UPDATE SET
                state = EXCLUDED.state,
                updated_at = NOW()
            """,
            (conversation_id, state_json),
        )

    logger.info(
        "Saved state for conversation: %s",
        conversation_id,
    )
