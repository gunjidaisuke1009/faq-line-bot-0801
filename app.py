from flask import Flask, request, abort
from linebot.v3.webhook import WebhookHandler
from linebot.v3.messaging import MessagingApi, Configuration, ApiClient
from linebot.v3.webhooks import MessageEvent, TextMessageContent
from linebot.v3.messaging.models import TextMessage, ReplyMessageRequest

from google.oauth2 import service_account
from googleapiclient.discovery import build
from difflib import get_close_matches
import openai
import os
import json

app = Flask(__name__)

# 環境変数から各種キーを取得
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")
GOOGLE_CREDENTIALS_JSON = os.getenv("GOOGLE_CREDENTIALS_JSON")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# LINE API 設定
configuration = Configuration(access_token=LINE_CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(LINE_CHANNEL_SECRET)

# OpenAI 設定
openai.api_key = OPENAI_API_KEY

# Google Sheets API 設定
credentials_info = json.loads(GOOGLE_CREDENTIALS_JSON)
credentials = service_account.Credentials.from_service_account_info(
    credentials_info,
    scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
)
sheets_service = build("sheets", "v4", credentials=credentials)
sheet = sheets_service.spreadsheets()

# 質問と回答の辞書を取得
def fetch_faq_data():
    result = sheet.values().get(spreadsheetId=SPREADSHEET_ID, range="A:B").execute()
    values = result.get("values", [])
    return {row[0]: row[1] for row in values if len(row) >= 2}

faq_data = fetch_faq_data()

@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers["X-Line-Signature"]
    body = request.get_data(as_text=True)

    try:
        handler.handle(body, signature)
    except Exception as e:
        print("Webhook Error:", e)
        abort(400)

    return "OK", 200

@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_msg = event.message.text.strip()

    # 近い質問を探す
    matched = get_close_matches(user_msg, faq_data.keys(), n=1, cutoff=0.6)

    if matched:
        reply = faq_data[matched[0]]
    else:
        # OpenAIで補完
        completion = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": f"質問: {user_msg}"}]
        )
        reply = completion.choices[0].message["content"]

    # LINEに返信
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply)]
            )
        )

if __name__ == "__main__":
    app.run()
