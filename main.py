
import os
import requests
from flask import Flask, request

app = Flask(__name__)

TOKEN = os.environ["BOT_TOKEN"]
API = f"https://api.telegram.org/bot{TOKEN}"

def send_message(chat_id, text):
    requests.post(
        f"{API}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=20
    )

def search_movies(query):
    url = "https://archive.org/advancedsearch.php"
    params = {
        "q": f'title:"{query}" AND mediatype:movies',
        "fl[]": ["identifier", "title", "year"],
        "rows": 5,
        "output": "json"
    }
    response = requests.get(url, params=params, timeout=25)
    response.raise_for_status()
    return response.json()["response"]["docs"]

def get_movie(identifier):
    url = f"https://archive.org/metadata/{identifier}"
    response = requests.get(url, timeout=25)
    response.raise_for_status()
    return response.json()

def approved_license(metadata):
    license_url = metadata.get("metadata", {}).get("licenseurl", "")
    allowed = [
        "creativecommons.org/publicdomain/mark/",
        "creativecommons.org/publicdomain/zero/",
        "creativecommons.org/licenses/by/",
        "creativecommons.org/licenses/by-sa/"
    ]
    return any(x in license_url.lower() for x in allowed)

def find_video(metadata):
    for file in metadata.get("files", []):
        name = file.get("name", "")
        size = int(file.get("size", 0) or 0)

        if name.lower().endswith(".mp4") and 0 < size <= 50 * 1024 * 1024:
            return name
    return None

@app.route("/", methods=["GET"])
def home():
    return "Azox Movies Bot is running!"

@app.route("/webhook", methods=["POST"])
def webhook():
    update = request.get_json(silent=True) or {}
    message = update.get("message", {})
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    text = message.get("text", "").strip()

    if not chat_id or not text:
        return "OK"

    if text == "/start":
        send_message(
            chat_id,
            "Welcome to Azox Movies 🎬\nSend me a movie title to search."
        )
        return "OK"

    try:
        results = search_movies(text)

        if not results:
            send_message(chat_id, "No matching movies found.")
            return "OK"

        for movie in results:
            identifier = movie["identifier"]
            title = movie.get("title", "Unknown title")
            year = movie.get("year", "Unknown year")
            link = f"https://archive.org/details/{identifier}"

            details = get_movie(identifier)

            if not approved_license(details):
                send_message(
                    chat_id,
                    f"{title} ({year})\n"
                    "License not verified. Please use the official source:\n"
                    f"{link}"
                )
                continue

            video = find_video(details)

            if video:
                video_url = (
                    f"https://archive.org/download/{identifier}/"
                    f"{requests.utils.quote(video, safe='/')}"
                )
                result = requests.post(
                    f"{API}/sendVideo",
                    data={
                        "chat_id": chat_id,
                        "video": video_url,
                        "caption": f"{title} ({year})"
                    },
                    timeout=60
                )

                if result.ok:
                    continue

            send_message(
                chat_id,
                f"{title} ({year})\n"
                "A direct video is not available within Telegram's limit.\n"
                f"Official source: {link}"
            )

    except Exception:
        send_message(
            chat_id,
            "Sorry, search failed. Please try again later."
        )

    return "OK"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
