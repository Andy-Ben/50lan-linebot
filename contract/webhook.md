# 契約 v1.0：webhook 模式（LINE 介面）

`score.py --mode webhook` 用這份規格，從外面測你們的 LINE 接頭（adapter）。真的 LINE 也走同一條路，所以**照 LINE 官方的格式做，不另外發明**。這份只多規定四件事：設定從 `.env` 讀、三個網址、回覆加一個 header、10 秒內回完。

> **`team-kit/server.py` 已經照這份規格寫好了**（說明：`team-kit/server-guide.md`）：填兩個金鑰就能接 LINE，`python server.py --test` 給 score.py 測。下面是給想自己寫接頭、或想看懂它在做什麼的人。
>
> 寫好之後先跑 `python -X utf8 tools/score.py --smoke`：逐項檢查這份文件的規定，打 ✗ 的會說怎麼修（見 `team-guide.md` 第 2 節）。

## 1. 設定一律從 `.env` 讀，不寫死在程式裡

| 名稱 | 意思 | 例子 |
|---|---|---|
| `PORT` | 伺服器聽哪個 port | `8000` |
| `WEBHOOK_URL` | LINE（或 score.py）送訊息來的完整網址 | `http://localhost:8000/callback`、`https://xxxx.trycloudflare.com/callback` |
| `LINE_CHANNEL_SECRET` | 驗簽章用 | LINE Developers 後台的 Channel secret |
| `LINE_CHANNEL_ACCESS_TOKEN` | 呼叫 LINE API 用 | 後台的 Channel access token |
| `LINE_API_BASE` | 呼叫 LINE API 的網址開頭 | 真的：`https://api.line.me`；score.py 的模擬 LINE：`http://localhost:8766` |
| `LINE_API_DATA_BASE` | 下載語音、照片的網址開頭 | 真的：`https://api-data.line.me`；模擬 LINE：和 `LINE_API_BASE` 一樣 |

`.env` 不進 git；repo 裡放一份 `.env.example`（只有名稱，沒有值）。

## 2. 伺服器要有的三個網址

| 方法與路徑 | 做什麼 |
|---|---|
| `POST <WEBHOOK_URL 的路徑>`（例如 `/callback`） | 收 LINE 的 webhook。先驗簽章，不對就回 400。 |
| `GET /health` | 回 `{"ok": true, "contract": "1.0"}`：講師的程式先用它確認你們開著。 |
| `GET /table?group=<groupId>` | 回這個群組的 `export_table(state)`，JSON 陣列，每個元素是一個 OrderLine 的欄位。 |

**每個群組各有自己的 state**（用 `source.groupId` 分開）。score.py 每份事件紀錄用不同的 groupId。

## 3. 收到 webhook 之後

1. **驗簽章**：`X-Line-Signature` ＝ base64( HMAC-SHA256( channel secret, 原始 body ) )。
2. 每個 `events[]` 轉成契約的 `Event`：
   - `id`：用 `webhookEventId`（LINE 重送時會一樣，`deliveryContext.isRedelivery` 是 true）。
   - `ts`：`timestamp`（毫秒）換成台北時間 `HH:MM:SS`。
   - `user`：用 `GET {LINE_API_BASE}/v2/bot/group/{groupId}/member/{userId}` 拿 `displayName`。
   - `type`：`message.type`，只處理 `text`、`audio`、`image`、`sticker`；其他事件（加入群組等）略過。
   - 語音、照片：`GET {LINE_API_DATA_BASE}/v2/bot/message/{message.id}/content` 下載成檔案，`file` 是檔案路徑。
3. 呼叫 `handle(event, state)`，把回來的 `Reply` 用 **reply API** 送出：
   `POST {LINE_API_BASE}/v2/bot/message/reply`，body `{"replyToken": ..., "messages": [{"type": "text", "text": ...}, ...]}`（一次最多 5 則）。
4. **加一個 header 說明每則的 kind**：`X-Order-Bot-Kind: clarify`；好幾則就用逗號，順序和 `messages` 一樣，例如 `confirm,clarify`。真的 LINE 會忽略這個 header；score.py 靠它知道哪一則是追問。沒有這個 header，全部當成 `other`。
5. **回覆送出之後**，再回 HTTP 200。整個過程要在 **10 秒內**。

想主動推訊息（不是回覆某一則）可以用 `POST {LINE_API_BASE}/v2/bot/message/push`，一樣加 `X-Order-Bot-Kind`；score.py 會把它算在最近一則訊息上。

## 4. 用 line-bot-sdk 的話（2026-12-10 用 v3.28.0 查過）

- `MessagingApi` 的網址寫死在 `line_base_path`，**`Configuration(host=...)` 沒有用**。要指到模擬 LINE，建立之後改它：`api.line_base_path = os.environ["LINE_API_BASE"]`。
- `MessagingApiBlob`（下載語音、照片）的網址寫死在每個函式裡，**改不了**。下載請自己用 `requests` 呼叫第 3 點的網址。
- 加 header：`api.reply_message(ReplyMessageRequest(...), _headers={"X-Order-Bot-Kind": "clarify"})`。
- 最簡單的做法：所有對 LINE 的呼叫（回覆、下載、查名字）集中在一個檔案、三個函式，用 `requests` 寫，二十幾行就夠。

## 5. 每次開 Colab 網址都會變：自動更新 webhook

tunnel 給的網址每次不同。啟動時呼叫一次：

```
PUT https://api.line.me/v2/bot/channel/webhook/endpoint
Authorization: Bearer <LINE_CHANNEL_ACCESS_TOKEN>
{"endpoint": "<新的 WEBHOOK_URL>"}
```

（line-bot-sdk：`MessagingApi.set_webhook_endpoint(...)`。）這樣不用每次進 LINE 後台貼網址。
