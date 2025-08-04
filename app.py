from flask import Flask, render_template, request, jsonify
from transformers import pipeline
import sqlite3
import os
import random

app = Flask(__name__)

DB_FILE = "godchat.db"
generator = pipeline("text-generation", model="EleutherAI/gpt-j-6B")

PLACEHOLDERS = [
    "Jak myślisz, czym jest prawdziwa moc?",
    "Co byś zrobił, gdybyś był człowiekiem?",
    "Czy gniew zawsze prowadzi do ciemności?",
    "Czy lojalność to słabość, czy siła?",
    "Kto według ciebie zasługuje na władzę?"
]

# === Baza danych ===
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT,
            message TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS persona (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            description TEXT
        )
    ''')
    conn.commit()
    conn.close()

def save_message(sender, message):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO chat_history (sender, message) VALUES (?, ?)", (sender, message))
    conn.commit()
    conn.close()

def load_last_messages(limit=20):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT sender, message FROM chat_history ORDER BY id DESC LIMIT ?", (limit,))
    rows = c.fetchall()
    conn.close()
    return rows[::-1]

def get_persona():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT description FROM persona ORDER BY id DESC LIMIT 1")
    row = c.fetchone()
    conn.close()
    return row[0] if row else "AI zaczyna jako czysta pustka, uczy się z każdej rozmowy."

def update_persona():
    history = load_last_messages(50)
    if len(history) < 10:
        return
    context = "\n".join([f"{s}: {m}" for s, m in history])
    prompt = (f"Na podstawie poniższej rozmowy podsumuj w 2-3 zdaniach jakim staje się AI.\n"
              f"Rozmowa:\n{context}\n\nOpis osobowości AI:")
    summary = generator(prompt, max_length=80, do_sample=True, temperature=0.7)[0]["generated_text"]
    summary_clean = summary.split("Opis osobowości AI:")[-1].strip().split("\n")[0]

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO persona (description) VALUES (?)", (summary_clean,))
    conn.commit()
    conn.close()

# === Komendy admina ===
def handle_command(cmd, user_input):
    if cmd == "/wipe":
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM chat_history")
        c.execute("DELETE FROM persona")
        conn.commit()
        conn.close()
        return "🧠 Pamięć AI wymazana. Zaczyna od zera."
    elif cmd == "/persona":
        return f"🧩 Aktualna osobowość AI:\n{get_persona()}"
    elif cmd == "/export":
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT sender, message FROM chat_history ORDER BY id")
        rows = c.fetchall()
        conn.close()
        return "📜 Historia rozmów:\n\n" + "\n".join([f"{s}: {m}" for s, m in rows])
    elif cmd == "/help":
        return "📖 Komendy admina:\n/wipe – reset pamięci\n/persona – pokaż osobowość\n/export – wyeksportuj rozmowy"
    else:
        return "❓ Nie znam tej komendy."

# === AI ===
def generate_ai_response(user_input):
    # user_input ma formę: "username: wiadomość"
    if ": " not in user_input:
        # Jeśli nie podano username, traktujemy całość jako wiadomość
        sender = "user"
        message = user_input
    else:
        sender, message = user_input.split(": ", 1)

    save_message(sender, message)

    # Komendy
    if message.startswith("/"):
        parts = message.split()
        cmd = parts[0]
        return handle_command(cmd, message)

    persona = get_persona()
    history = load_last_messages(10)
    context = "\n".join([f"{s}: {m}" for s, m in history])
    prompt = f"{persona}\nHistoria rozmowy:\n{context}\nAI:"
    raw_response = generator(prompt, max_length=150, do_sample=True, temperature=0.7)[0]["generated_text"]
    response = raw_response.split("AI:")[-1].strip().split("\n")[0]

    # 30% szans, że dorzuci pytanie
    if random.random() < 0.3:
        response += " A jak ty to widzisz?"

    save_message("ai", response)

    total_msgs = len(load_last_messages(1000))
    if total_msgs % 20 == 0:
        update_persona()

    return response

# === Routes ===
@app.route("/")
def index():
    placeholder = random.choice(PLACEHOLDERS)
    return render_template("index.html", placeholder=placeholder)

@app.route("/chat", methods=["POST"])
def chat():
    data = request.json
    user_input = data.get("prompt")
    response = generate_ai_response(user_input)
    return jsonify({"response": response})

if __name__ == "__main__":
    init_db()
    print("🔥 GodChat uruchomiony – AI zaczyna jako czysta karta.")
    app.run(host="0.0.0.0", port=5000, debug=True)
