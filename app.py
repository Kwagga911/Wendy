import os
import re
import json
import urllib.request
import urllib.parse
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
SA_TIME = ZoneInfo("Africa/Johannesburg")

BIN_ID = os.environ.get("JSONBIN_BIN_ID", "")
API_KEY = os.environ.get("JSONBIN_API_KEY", "")
BASE_URL = f"https://api.jsonbin.io/v3/b/{BIN_ID}" if BIN_ID else ""
LOCAL_FILE = "/tmp/ma_baker_data.json"

def now_sa():
    return datetime.now(SA_TIME)

def local_load():
    try:
        if os.path.exists(LOCAL_FILE):
            with open(LOCAL_FILE, "r") as f:
                d = json.load(f)
                if isinstance(d, dict) and "reminders" in d:
                    return d
    except Exception as e:
        print(f"Local load failed: {e}", flush=True)
    return {"reminders": [], "last_briefing_date": ""}

def local_save(data):
    try:
        with open(LOCAL_FILE, "w") as f:
            json.dump(data, f)
        return True
    except Exception as e:
        print(f"Local save failed: {e}", flush=True)
        return False

def cloud_load():
    # Try cloud first, fall back to local file
    if BIN_ID and API_KEY:
        try:
            req = urllib.request.Request(BASE_URL + "/latest", headers={"X-Master-Key": API_KEY})
            with urllib.request.urlopen(req, timeout=10) as res:
                data = json.loads(res.read().decode())
                record = data.get("record", {})
                if isinstance(record, dict) and "reminders" in record:
                    return record
        except Exception as e:
            print(f"Cloud load failed, using local: {e}", flush=True)
    return local_load()

def cloud_save(data):
    # ALWAYS save locally, AND try cloud if configured
    local_ok = local_save(data)
    if BIN_ID and API_KEY:
        try:
            payload = json.dumps(data).encode()
            req = urllib.request.Request(BASE_URL, data=payload, method="PUT", headers={
                "Content-Type": "application/json",
                "X-Master-Key": API_KEY
            })
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status in (200, 201)
        except Exception as e:
            print(f"Cloud save failed, local saved: {e}", flush=True)
    return local_ok

def parse_reminder(text):
    text_low = text.lower().strip()
    now = now_sa()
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

def do_research(query):
    try:
        q = urllib.parse.quote(query.strip())
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{q}"
        req = urllib.request.Request(url, headers={"User-Agent": "MaBaker/1.0"})
        with urllib.request.urlopen(req, timeout=8) as res:
            d = json.loads(res.read().decode())
            extract = d.get("extract", "")
            title = d.get("title", query)
            if extract:
                return f"{title}: {extract[:600]}"
    except Exception:
        pass
    try:
        q = urllib.parse.quote(query.strip())
        url = f"https://api.duckduckgo.com/?q={q}&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(url, headers={"User-Agent": "MaBaker/1.0"})
        with urllib.request.urlopen(req, timeout=8) as res:
            d = json.loads(res.read().decode())
            abstract = d.get("AbstractText", "")
            if abstract:
                return abstract[:700]
    except Exception as e:
        print(f"Research failed: {e}", flush=True)
    return None

def ma_set_reply(time_str, task):
    return random.choice([
        f"Ag shame, darling! Okay, Ma heard you. I'll remind you at {time_str} to {task}. Don't go forgetting again, shame.",
        f"Eish, my love! Sorted. {time_str} — {task}. Honestly, what would you do without Ma Baker?",
        f"Oh lovely, another thing for Ma to remember for you! {time_str} to {task}. Consider it done, darling.",
        f"Ja ja, I heard you the first time! {time_str}, {task}. I'll be right here nagging you, don't worry.",
        f"Done, my darling! {time_str} to {task}. Ma Baker never forgets. Unlike SOME people..."
    ])

HTML = """
<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ma Baker</title>
<style>
body{font-family:sans-serif;background:#111;color:#fff;max-width:600px;margin:0 auto;padding:20px}
#chat{height:54vh;overflow-y:auto;border:1px solid #333;border-radius:12px;padding:12px;margin-bottom:12px;background:#1a1a1a}
.msg{margin:8px 0;padding:10px 12px;border-radius:12px;max-width:88%;white-space:pre-wrap}
.user{background:#7c5cff;margin-left:auto;text-align:right}
.bot{background:#222}
.speak-btn{background:none;border:none;font-size:18px;cursor:pointer;margin-left:6px}
.topbar{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
.toggle{padding:8px 12px;border-radius:20px;border:1px solid #555;background:#222;color:#fff;cursor:pointer}
.toggle.on{background:#7c5cff;border-color:#7c5cff}
.controls{display:flex;gap:8px;align-items:center}
input{flex:1;padding:12px;border-radius:10px;border:none;min-width:0}
button.send{padding:12px 16px;border-radius:10px;border:none;background:#7c5cff;color:#fff;font-weight:bold;cursor:pointer}
button.mic{padding:12px 14px;border-radius:50%;border:2px solid #7c5cff;background:#222;color:#fff;font-size:20px;cursor:pointer}
button.mic.listening{background:#ff3b30;border-color:#ff3b30;animation:pulse 1s infinite}
@keyframes pulse{0%{transform:scale(1)}50%{transform:scale(1.1)}100%{transform:scale(1)}}
#status{font-size:12px;color:#aaa;text-align:center;margin-bottom:6px;min-height:16px}
</style></head>
<body>
<div class="topbar"><h2>💜 Ma Baker</h2><div><button id="notifyBtn" class="toggle" onclick="enableNotifications()">🔔 Notify Me</button> <button id="speakToggle" class="toggle on" onclick="toggleSpeak()">🔊 Speak: ON</button></div></div>
<div id="chat"></div>
<div id="status"></div>
<div class="controls">
<input id="inp" placeholder="Talk to Ma Baker..." autocomplete="off">
<button class="mic" id="micBtn" onclick="toggleMic()">🎤</button>
<button class="send" onclick="send()">Send</button>
</div>
<script>
let chat=document.getElementById('chat');
let speakOn=true; let recognition=null; let listening=false; let britishVoice=null;
function pickBritishVoice(){
  let voices = window.speechSynthesis.getVoices();
  britishVoice = voices.find(v=>v.lang==='en-GB' && v.name.toLowerCase().includes('female'))
    || voices.find(v=>v.lang==='en-GB') || voices.find(v=>v.lang.startsWith('en')) || null;
}
if('speechSynthesis' in window){ pickBritishVoice(); window.speechSynthesis.onvoiceschanged = pickBritishVoice; }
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
  u.lang='en-GB'; u.rate=0.95; u.pitch=1.05;
  if(britishVoice) u.voice=britishVoice;
  window.speechSynthesis.speak(u);
}
function setStatus(t){ document.getElementById('status').innerText=t; }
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
function toggleMic(){
  let SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if(!SR){ setStatus('Voice not supported - use Chrome / Safari'); return; }
  if(listening){ recognition.stop(); return; }
  if(!recognition){
    recognition=new SR();
    recognition.lang='en-GB'; recognition.interimResults=false; recognition.continuous=false;
    recognition.onstart=()=>{ listening=true; document.getElementById('micBtn').classList.add('listening'); setStatus('🎤 Listening, darling... speak now'); };
    recognition.onend=()=>{ listening=false; document.getElementById('micBtn').classList.remove('listening'); setStatus(''); };
    recognition.onerror=(e)=>{ listening=false; document.getElementById('micBtn').classList.remove('listening'); setStatus('Mic error: '+e.error); };
    recognition.onresult=(e)=>{ let txt=e.results[0][0].transcript; document.getElementById('inp').value=txt; setStatus('Heard: "'+txt+'" - sending...'); send(); };
  }
  try{ recognition.start(); }catch(err){ setStatus('Tap 🎤 again'); }
}
async function enableNotifications(){
  if(!('Notification' in window)){ setStatus('Notifications not supported'); return; }
  let perm = await Notification.requestPermission();
  if(perm==='granted'){ document.getElementById('notifyBtn').innerText='🔔 Notifications ON'; document.getElementById('notifyBtn').className='toggle on'; }
}
if('Notification' in window && Notification.permission==='granted'){
  document.getElementById('notifyBtn').innerText='🔔 Notifications ON'; document.getElementById('notifyBtn').className='toggle on';
}
setInterval(async ()=>{
  try{
    let r=await fetch('/check'); let j=await r.json();
    if(j.due && j.due.length>0){
      let msg='⏰ EISH! Darling! Time for: '+j.due.join(', ')+'. Ma told you!';
      add(msg,'bot');
      if('Notification' in window && Notification.permission==='granted'){ new Notification('Ma Baker ⏰', {body: 'Time for: '+j.due.join(', ')}); }
    }
  }catch(e){}
}, 30000);
add('Oh hello, darling! Ma Baker is here. Eish, what are we forgetting today?','bot');
</script></body></html>
"""

@app.route("/")
def home():
    return render_template_string(HTML)

@app.route("/debug")
def debug():
    data = cloud_load()
    return jsonify({
        "bin_configured": bool(BIN_ID and API_KEY),
        "server_time_sa": now_sa().isoformat(),
        "reminders": data.get("reminders", []),
        "count": len(data.get("reminders", []))
    })

@app.route("/check")
def check():
    data = cloud_load()
    reminders = data.get("reminders", [])
    now = now_sa()
    due = []
    remaining = []
    for r in reminders:
        try:
            dt = datetime.fromisoformat(r["time"])
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=SA_TIME)
            if dt <= now:
                due.append(r)
            else:
                remaining.append(r)
        except:
            remaining.append(r)
    if due:
        data["reminders"] = remaining
        cloud_save(data)
        return jsonify({"due": [d["task"] for d in due]})
    return jsonify({"due": []})

@app.route("/chat", methods=["POST"])
def chat():
    data_in = request.get_json() or {}
    msg = data_in.get("message", "").strip()
    low = msg.lower()
    data = cloud_load()
    reminders = data.get("reminders", [])
    now = now_sa()
    due = []
    for r in reminders:
        try:
            dt = datetime.fromisoformat(r["time"])
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=SA_TIME)
            if dt <= now:
                due.append(r)
        except:
            pass

    research_match = re.match(r'^(?:ma baker[,]? )?(?:research|look up|search|find out|what is|who is|tell me about)\s+(.+)', low)
    if research_match and "remind" not in low and "reminder" not in low:
        topic = research_match.group(1).strip()
        topic = re.sub(r'\s+for me$', '', topic)
        result = do_research(topic)
        if result:
            reply = f"Right, darling, Ma went and looked it up for you! Here's what I found on {topic}:\n\n{result}"
        else:
            reply = f"Eish, darling, I tried to look up {topic} but the internet is being difficult today, shame."
        return jsonify({"reply": reply})

    # FIXED: accepts "my reminder", "my reminders", "what is my reminder", "show reminder", etc.
    if "reminder" in low:
        if "clear" in low or "delete all" in low:
            data["reminders"] = []
            cloud_save(data)
            return jsonify({"reply": "Ag, fine! All cleared, darling. Fresh start."})
        if not reminders:
            return jsonify({"reply": "Ag shame, you've got nothing, darling. Absolutely nothing. Quite the organised life you're living, hey?"})
        lines = []
        for r in sorted(reminders, key=lambda x: x["time"]):
            try:
                dt = datetime.fromisoformat(r["time"])
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=SA_TIME)
                lines.append(f"• {dt.strftime('%H:%M')} - {r['task']}")
            except:
                lines.append(f"• {r['task']}")
        reply = "Right, let me check my little notebook, darling...\n" + "\n".join(lines)
        return jsonify({"reply": reply})

    if "remind" in low or low.startswith("set reminder"):
        target, task = parse_reminder(msg)
        if not target or not task:
            return jsonify({"reply": "Eish, darling, speak properly to Ma! Try: 'remind me at 17:00 to call mom' or 'remind me in 10 minutes to test cloud'."})
        reminders.append({"time": target.isoformat(), "task": task})
        data["reminders"] = reminders
        saved = cloud_save(data)
        if not saved:
            return jsonify({"reply": f"Eish, darling, I couldn't save it! Something is wrong with my notebook."})
        return jsonify({"reply": ma_set_reply(target.strftime('%H:%M'), task)})
    if due:
        return jsonify({"reply": f"⏰ EISH! Darling! Time for: {', '.join([d['task'] for d in due])}. Ma told you!"})
    return jsonify({"reply": "Ja, I'm here, darling. Talk to Ma. Try: 'remind me in 10 minutes to test cloud', 'my reminders', or 'Ma Baker, research Parys'."})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
