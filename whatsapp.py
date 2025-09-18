# duma_whatsapp_bot.py
from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
from twilio.rest import Client
import difflib
import threading, time
from datetime import datetime
import parsedatetime as pdt
import os
import traceback

app = Flask(__name__)

# =======================
# Twilio Setup (use env vars)
# =======================
account_sid = os.getenv("TWILIO_ACCOUNT_SID", "your_account_sid")
auth_token = os.getenv("TWILIO_AUTH_TOKEN", "your_auth_token")
twilio_number = os.getenv("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")
client = Client(account_sid, auth_token)

# =======================
# Shared Data
# =======================
reminders = []   # reminders: {"user": str, "text": str, "time": datetime}
reminders_lock = threading.Lock()
messages = []    # chat history
group_members = set()  # users added by admin
cal = pdt.Calendar()

# =======================
# Slang + Commands
# =======================
slang_map = {
    "sasa": "hi", "niaje": "hi", "mambo": "hi", "vipi": "hi",
    "poa": "fine", "fiti": "fine", "sawa": "ok", "kwema": "ok",
    "msaada": "help", "huduma": "services", "matukio": "events",
    "mawasiliano": "contact", "kuhusu": "about", "karibu": "welcome",
    "kumbusho": "reminder", "ratiba": "timetable", "magonjwa": "disease",
    "dawa": "drugs"
}

valid_commands = {
    "1": "about", "about": "about",
    "2": "services", "services": "services",
    "3": "contact", "contact": "contact",
    "4": "events", "events": "events",
    "5": "timetable", "timetable": "timetable",
    "6": "notes", "notes": "notes",
    "7": "disease", "disease": "disease",
    "8": "add reminder", "add reminder": "add reminder",
    "9": "show reminders", "show reminders": "show reminders",
    "10": "chat", "chat": "chat",
    "11": "join", "join": "join",
    "menu": "menu", "help": "menu",
    "hi": "hi", "hello": "hi", "ok": "hi", "fine": "hi"
}

# =======================
# Animal Diseases Database
# =======================
disease_info = {
    "anthrax": {
        "cause": "Bacillus anthracis (bacteria)",
        "symptoms": "Sudden death, bleeding from body openings, swelling of neck/chest.",
        "treatment": "No effective treatment once acute, but vaccination prevents outbreaks.",
        "prevention": "Annual vaccination, proper disposal of carcasses."
    },
    "foot and mouth": {
        "cause": "FMD virus (highly contagious)",
        "symptoms": "Fever, blisters in mouth/hooves, drooling, lameness.",
        "treatment": "No cure, supportive care only.",
        "prevention": "Movement control, vaccination, strict biosecurity."
    },
    "rabies": {
        "cause": "Rabies virus (transmitted by bites).",
        "symptoms": "Behavior change, aggression, paralysis, death.",
        "treatment": "Fatal once signs appear.",
        "prevention": "Dog vaccination, post-exposure prophylaxis."
    },
    "east coast fever": {
        "cause": "Protozoa (Theileria parva) spread by brown ear tick.",
        "symptoms": "Fever, swollen lymph nodes, breathing problems, death in cattle.",
        "treatment": "Drugs like buparvaquone if given early.",
        "prevention": "Tick control, ECF vaccination."
    },
    "brucellosis": {
        "cause": "Brucella bacteria.",
        "symptoms": "Abortions, retained placenta, infertility.",
        "treatment": "No effective treatment in livestock.",
        "prevention": "Vaccination, testing and culling, avoid raw milk."
    }
}

# =======================
# Helpers
# =======================
def normalize_text(text):
    if not text:
        return ""
    text = text.strip().lower()
    words = text.split()
    normalized = [slang_map.get(w, w) for w in words]
    joined = " ".join(normalized)

    if joined in valid_commands:
        return valid_commands[joined]

    closest = difflib.get_close_matches(joined, list(valid_commands.keys()), n=1, cutoff=0.7)
    if closest:
        return valid_commands[closest[0]]

    return joined

def broadcast_message(sender, text):
    messages.append(f"👤 {sender}: {text}")
    if len(messages) > 30:
        messages.pop(0)

def explain_reminder():
    return (
        "📝 *How to set a reminder:*\n"
        "• `add reminder exam tomorrow at 9am`\n"
        "• `remind me to call John at 5pm`\n"
        "• `set reminder buy drugs Monday 10am`\n\n"
        "✅ I’ll remember it and remind you when the time comes!"
    )

def parse_reminder_time(text):
    try:
        time_struct, parse_status = cal.parse(text)
        if parse_status == 0:
            return None, None
        reminder_time = datetime(*time_struct[:6])
        return reminder_time, text
    except Exception:
        return None, None

# =======================
# Reminder Checker (thread-safe)
# =======================
def reminder_loop():
    while True:
        try:
            now = datetime.now()
            to_send = []
            with reminders_lock:
                for r in reminders:
                    if r["time"] <= now:
                        to_send.append(r)
                for r in to_send:
                    try:
                        client.messages.create(
                            from_=twilio_number,
                            to=f"whatsapp:{r['user']}",
                            body=f"⏰ Reminder: {r['text']}"
                        )
                        print(f"⏰ Sent reminder to {r['user']}: {r['text']}")
                    except Exception as send_err:
                        print("Error sending reminder to", r['user'], send_err)
                    try:
                        reminders.remove(r)
                    except ValueError:
                        pass
        except Exception:
            traceback.print_exc()
        time.sleep(15)

threading.Thread(target=reminder_loop, daemon=True).start()

# =======================
# Flask WhatsApp Route
# =======================
@app.route("/whatsapp", methods=["POST"])
def whatsapp_reply():
    incoming_msg = request.form.get("Body", "")
    sender = request.form.get("From", "").split(":")[-1]
    resp = MessagingResponse()
    msg = resp.message()

    command = normalize_text(incoming_msg)

    if "how to set reminder" in incoming_msg.lower():
        msg.body(explain_reminder())

    elif command == "hi":
        msg.body(f"👋 Hello {sender}!\n"
                 f"I’m *Duma*, your Animal Health Class Assistant.\n"
                 f"Type `menu` to see options.")

    elif command == "menu":
        msg.body("📌 *Duma Animal Health Menu:*\n"
                 "1️⃣ About Department → about / 1\n"
                 "2️⃣ Services → services / 2\n"
                 "3️⃣ Contact Info → contact / 3\n"
                 "4️⃣ Events → events / 4\n"
                 "5️⃣ Class Timetable → timetable / 5\n"
                 "6️⃣ Notes → notes <topic> / 6\n"
                 "7️⃣ Disease Info → disease <name> / 7\n"
                 "8️⃣ Add Reminder → add reminder <text + time> / 8\n"
                 "9️⃣ Show Reminders → show reminders / 9\n"
                 "🔟 Chat Mode → chat <message> / 10\n"
                 "1️⃣1️⃣ Join Class Chat → join / 11\n")

    elif command == "about":
        msg.body("🏫 *About Department:*\n"
                 "- We train future animal health professionals.\n"
                 "- Courses: Veterinary studies, livestock management.\n"
                 "- Research & community outreach.\n\n"
                 "Type `menu` to go back.")

    elif command == "services":
        msg.body("🛠 *Services Offered:*\n"
                 "• Animal treatment & vaccination\n"
                 "• Disease diagnosis\n"
                 "• Field training for students\n"
                 "• Community outreach programs\n\n"
                 "Reply `menu` to return.")

    elif command == "contact":
        msg.body("📞 *Contact Info:*\n"
                 "Admin: Caleb Leshan Kasura\n"
                 "📱 Phone: 0746522703\n"
                 "📧 Email: calebkasura6@gmail.com\n\n"
                 "Reply `menu` to return.")

    elif command == "events":
        msg.body("📅 *Upcoming Events:*\n"
                 "- Field visit (Sept 15)\n"
                 "- Guest lecture on livestock diseases (Sept 30)\n"
                 "- Student practical exams (Oct 10)\n\n"
                 "Reply `menu` to return.")

    elif command == "timetable":
        msg.body("📚 *Class Timetable:*\n"
                 "Mon: Parasitology - 10am\n"
                 "Tue: Anatomy - 2pm\n"
                 "Wed: Physiology - 9am\n"
                 "Thu: Pathology - 11am\n"
                 "Fri: Practical Lab - 1pm\n\n"
                 "Reply `menu` to return.")

    elif command.startswith("notes"):
        topic = incoming_msg.lower().replace("notes", "").replace("6", "").strip()
        if topic:
            msg.body(f"📖 *Notes on {topic.title()}:*\n"
                     f"Here’s a summary and reference link (to be added).\n\n"
                     f"Reply `menu` to return.")
        else:
            msg.body("📖 Use: `notes <topic>`\nExample: `notes parasites`")

    elif command.startswith("disease"):
        disease = incoming_msg.lower().replace("disease", "").replace("7", "").strip()
        if disease:
            if disease in disease_info:
                info = disease_info[disease]
                msg.body(f"🦠 *Disease Info: {disease.title()}*\n"
                         f"- Cause: {info['cause']}\n"
                         f"- Symptoms: {info['symptoms']}\n"
                         f"- Treatment: {info['treatment']}\n"
                         f"- Prevention: {info['prevention']}\n\n"
                         f"Reply `menu` to return.")
            else:
                msg.body(f"⚠️ Sorry, I don’t have info on *{disease.title()}* yet.\n"
                         f"Try: Anthrax, Foot and Mouth, Rabies, East Coast Fever, Brucellosis.")
        else:
            msg.body("🦠 Use: `disease <name>`\nExample: `disease anthrax`")

    # ✅ Improved Reminder Handling
    elif (incoming_msg.lower().startswith("add reminder") or
          incoming_msg.lower().startswith("remind me") or
          incoming_msg.lower().startswith("set reminder")):
        reminder_text = (incoming_msg.lower()
                         .replace("add reminder", "")
                         .replace("remind me", "")
                         .replace("set reminder", "")
                         .replace("8", "")
                         .strip())
        if not reminder_text:
            msg.body("⚠️ Use format: `add reminder <your reminder + time>`\n\n" + explain_reminder())
        else:
            reminder_time, _ = parse_reminder_time(reminder_text)
            if reminder_time:
                with reminders_lock:
                    reminders.append({"user": sender, "text": reminder_text, "time": reminder_time})
                msg.body(f"✅ Reminder saved for *{sender}*:\n- {reminder_text}\n- At {reminder_time}")
            else:
                msg.body("⚠️ I couldn’t understand the time. Try again.\n\n" + explain_reminder())

    elif command == "show reminders":
        with reminders_lock:
            user_reminders = [r for r in reminders if r["user"] == sender]
        if user_reminders:
            lines = [f"⏰ {r['text']} → {r['time']}" for r in user_reminders]
            msg.body("📝 *Your Reminders:*\n" + "\n".join(lines))
        else:
            msg.body("📭 You don’t have any reminders yet.\n\n" + explain_reminder())

    elif command.startswith("chat"):
        text = incoming_msg.replace("chat", "").replace("10", "").strip()
        if sender not in group_members:
            msg.body("⚠️ You must `join` first before using chat.")
        elif text:
            broadcast_message(sender, text)
            history = "\n".join(messages[-5:])
            msg.body(f"💬 *Class Chat (latest)*:\n{history}")
        else:
            msg.body("⚠️ Use: `chat <message>`")

    elif command == "join":
        group_members.add(sender)
        msg.body(f"✅ {sender} joined the class chat! 🎉\nUse `chat <message>` to talk.")

    else:
        msg.body("🤖 Sorry, I didn’t understand that.\nType `menu` to see options.\n\n"
                 "💡 Tip: ask me 'how to set reminder'.")

    return str(resp)


if __name__ == "__main__":
    app.run(port=5000, debug=True)
