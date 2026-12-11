import os
import re
import json
import urllib.request
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

BIN_ID = os.environ.get("JSONBIN_BIN_ID", "")
API_KEY = os.environ.get("JSONBIN_API_KEY", "")
BASE_URL = f"https://api.jsonbin.io/v3/b/{BIN_ID}" if BIN_ID else ""

def cloud_load():
    if not BIN_ID or not API_KEY:
        return {"reminders": [], "last_briefing_date": ""}
    try:
        req = urllib.request.Request(BASE_URL + "/latest", headers={"X-Master-Key": API_KEY})
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.loads(res.read().decode())
            record = data.get("record", {})
            if isinstance(record, dict) and "reminders" in record:
                return record
            return {"reminders": [], "last_briefing_date": ""}
    except Exception as e:
        print(f"Cloud load failed: {e}", flush=True)
        return {"reminders": [], "last_briefing_date": ""}

def cloud_save(data):
    if not BIN_ID or not API_KEY:
        return False
    try:
        payload = json.dumps(data).encode()
        req = urllib.request.Request(BASE_URL, data=payload, method="PUT", headers={
            "Content-Type": "application/json",
            "X-Master-Key": API_KEY
        })
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status in (200, 201)
    except Exception as e:
        print(f"Cloud save failed: {e}", flush=True)
        return False

def parse_reminder(text):
    text_low = text.lower().strip()
    now = datetime.now()
    m = re.search(r'at\s+(\d{1,2}):(\d{2})\s+(?:to\s+)?(.+)', text_low)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        task = m.group(3).strip()
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        return target, task
    m = re.search(r'(?:in|for)\s+(\d+)\s*(minute|minutes|min|mins|hour|hours|hr|hrs)\s+(?:to\s+)?(.+)', text_low)
    if m:
        amount = int(m.group(1)); unit = m.group(2); task = m.group(3).strip()
        if task.startswith("to "): task = task[3:]
        target = now + timedelta(hours=amount) if (unit.startswith("hour") or unit.startswith("hr")) else now + timedelta(minutes=amount)
        return target, task
    return None, None

HTML = """
<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wendy</title>
<style>
body{font-family:sans-serif;background:#111;color:#fff;max-width:600px;margin:0 auto;padding:20px}
#chat{height:60vh;overflow-y:auto;border:1px solid #333;border-radius:12px;padding:12px;margin-bottom:12px;background:#1a1a1a}
.msg{margin:8px 0;padding:10px 12px;border-radius:12px;max-width:85%;position:relative}
.user{background:#7c5cff;margin-left:auto;text-align:right}
.bot{background:#222}
.speak-btn{background:none;border:none;font-size:18px;cursor:pointer;margin-left:6px}
.topbar{display:flex;justify-content:space-between;align-items:center}
.toggle{padding:8px 12px;border-radius:20px;border:1px solid #555;background:#222;color:#fff;cursor:pointer}
.toggle.on{background:#7c5cff;border-color:#7c5cff}
input{width:68%;padding:12px;border-radius:10px;border:none}
button.send{padding:12px 16px;border-radius:10px;border:none;background:#7c5cff;color:#fff;font-weight:bold}
</style></head>
<body>
<div class="topbar"><h2>💜 Wendy</h2><button id="speakToggle" class="toggle on" onclick="toggleSpeak()">🔊 Speak: ON</button></div>
<div id="chat"></div>
<div style="display:flex;gap:8px"><input id="inp" placeholder="Type to Wendy..." autocomplete="off"><button class="send" onclick="send()">Send</button></div>
<script>
let chat=document.getElementById('chat');
let speakOn=true;
function toggleSpeak(){
  speakOn=!speakOn;
  let b=document.getElementById('speakToggle');
  b.innerText=speakOn?'🔊 Speak: ON':'🔇 Speak: OFF';
  b.className='toggle'+(speakOn?' on':'');
  if(!speakOn) window.speechSynthesis.cancel();
}
function speak(text){
  if(!speakOn) return;
  if(!('speechSynthesis' in window)) return;
  window.speechSynthesis.cancel();
  let u=new SpeechSynthesisUtterance(text);
  u.rate=1; u.pitch=1;
  window.speechSynthesis.speak(u);
}
function add(t,cls){
  let d=document.createElement('div');d.className='msg '+cls;
  let span=document.createElement('span');span.innerText=t;d.appendChild(span);
  if(cls==='bot'){
    let btn=document.createElement('button');btn.className='speak-btn';btn.innerText='🔊';
    btn.onclick=()=>speak(t);d.appendChild(btn);
  }
  chat.appendChild(d);chat.scrollTop=chat.scrollHeight;
  if(cls==='bot') speak(t);
}
async function send(){
 let inp=document.getElementById('inp'); let txt=inp.value.trim(); if(!txt) return;
 add(txt,'user'); inp.value='';
 let r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:txt})});
 let j=await r.json(); add(j.reply,'bot');
}
document.getElementById('inp').addEventListener('keydown',e=>{if(e.key==='Enter') send()});
add('Hi! I am Wendy. Try: remind me in 10 minutes to test cloud','bot');
</script></body></html>
"""

@app.route("/")
def home():
    return render_template_string(HTML)

@app.route("/chat", methods=["POST"])
def chat():
    data_in = request.get_json() or {}
    msg = data_in.get("message", "").strip()
    low = msg.lower()
    data = cloud_load()
    reminders = data.get("reminders", [])
    now = datetime.now()
    due = [r for r in reminders if datetime.fromisoformat(r["time"]) <= now]
    if due:
        reminders = [r for r in reminders if datetime.fromisoformat(r["time"]) > now]
        data["reminders"] = reminders
        cloud_save(data)
    if "my reminders" in low or "show reminders" in low or "list reminders" in low:
        if not reminders:
            return jsonify({"reply": "You have no reminders yet."})
        lines = []
        for r in sorted(reminders, key=lambda x: x["time"]):
            dt = datetime.fromisoformat(r["time"])
            lines.append(f"• {dt.strftime('%H:%M')} - {r['task']}")
        reply = "Your reminders:\n" + "\n".join(lines)
        if due:
            reply = "⏰ Reminder: " + ", ".join([d["task"] for d in due]) + "\n\n" + reply
        return jsonify({"reply": reply})
    if "clear reminders" in low or "delete all reminders" in low:
        data["reminders"] = []
        cloud_save(data)
        return jsonify({"reply": "All reminders cleared."})
    if "remind" in low or low.startswith("set reminder"):
        target, task = parse_reminder(msg)
        if not target or not task:
            return jsonify({"reply": "Got it. Try: remind me at 17:00 to call mom. Or: remind me in 10 minutes to test cloud"})
        reminders.append({"time": target.isoformat(), "task": task})
        data["reminders"] = reminders
        cloud_save(data)
        return jsonify({"reply": f"Got it! I'll remind you at {target.strftime('%H:%M')} to {task}"})
    if due:
        return jsonify({"reply": "⏰ Reminder: " + ", ".join([d["task"] for d in due])})
    return jsonify({"reply": "I'm here. Try: 'remind me in 10 minutes to test cloud' or 'my reminders'"})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
