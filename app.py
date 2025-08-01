import os
import json
from flask import Flask, request, abort
from dotenv import load_dotenv
from difflib import get_close_matches
from linebot.v3.messaging import Configuration, ApiClient, MessagingApi
from linebot.v3.webhook import WebhookHandler
from linebot.v3.webhooks import MessageEvent, TextMessageContent
from linebot.v3.messaging.models import TextMessage, ReplyMessageRequest
from google.oauth2 import service_account
from googleapiclient.discovery import build
import openai

# 環境変数読み込み
load_dotenv()

app = Flask(__name__)
line_config = Configuration(access_token=os.getenv("LINE_CHANNEL_ACCESS_TOKEN"))
handler = WebhookHandler(os.getenv("LINE_CHANNEL_SECRET"))

# Google Sheets APIセットアップ
google_creds = service_account.Credentials.from_service_account_info(
    json.loads(os.getenv("GOOGLE_CREDENTIALS_JSON")),
    scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"]
)
sheet_service = build("sheets", "v4", credentials=google_creds)
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")

# OpenAI
openai.api_key = os.getenv("OPENAI_API_KEY")

def get_faq_answer(user_msg):
    sheet = sheet_service.spreadsheets()
    result = sheet.values().get(spreadsheetId=SPREADSHEET_ID, range="A2:B").execute()
    values = result.get("values", [])
    questions = [row[0] for row in values if row]
    matches = get_close_matches(user_msg, questions, n=1, cutoff=0.6)
    if matches:
        for row in values:
            if row[0] == matches[0]:
                return row[1]
    # 一致しなかったらOpenAIで補完
    completion = openai.ChatCompletion.create(
        model="gpt-3.5-turbo",
        messages=[{"role": "user", "content": f"質問: {user_msg}
適切に簡潔に答えてください。"}]
    )
    return completion.choices[0].message.content.strip()

@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except Exception as e:
        abort(400)
    return "OK"

@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_msg = event.message.text
    answer = get_faq_answer(user_msg)
    with ApiClient(line_config) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message(ReplyMessageRequest(
            reply_token=event.reply_token,
            messages=[TextMessage(text=answer)]
        ))

@app.route("/")
def home():
    return "LINE FAQ Bot is running."

if __name__ == "__main__":
    app.run(debug=True)
