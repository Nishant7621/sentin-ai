"""Open the loopback demo after FastAPI has finished loading its sample reports."""
import os
import threading
import time
import webbrowser

import requests
import uvicorn

URL = "http://127.0.0.1:8791/"


def ready():
    try:
        data = requests.get(URL + "health", timeout=1, allow_redirects=False).json()
        return (isinstance(data, dict) and data.get("demo") is True
                and data.get("bonus_features", {}).get("answer_mode") == "ollama")
    except (requests.RequestException, ValueError):
        return False


def open_demo():
    print("SentinAI demo available at " + URL)
    if not os.getenv("SENTINAI_NO_BROWSER"):
        webbrowser.open(URL)


def wait_for_server():
    for _ in range(60):
        if ready():
            open_demo()
            return
        time.sleep(0.5)


if __name__ == "__main__":
    if ready():
        open_demo()
    else:
        threading.Thread(target=wait_for_server, daemon=True).start()
        uvicorn.run("app.main:app", host="127.0.0.1", port=8791)
