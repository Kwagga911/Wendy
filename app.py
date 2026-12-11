from flask import Flask, request, jsonify, render_template_string
import datetime, re, json, os, urllib.request, urllib.parse

app = Flask(__name__)
FILE = "reminders.json"
BRIEF_FILE = "last_briefing.json"

# --- JSONBin Cloud Storage (for Render) ---
JSONBIN_BIN_ID = os.environ.get("JSONBIN_BIN_ID", "")
JSONBIN_API_KEY = os.environ.get("JSONBIN_API_KEY", "")

def cloud_get():
    if not JSONBIN_BIN_ID or not JSONBIN_API_KEY:
        return None
    try:
        req = urllib.request.Request(f"https://api.jsonbin.io/v3/b/{JSONBIN_BIN_ID}/latest", headers={"X-Master-Key": JSONBIN_API_KEY})
        with urllib.request.urlopen(req, timeout=5) as resp:
            j = json.load(resp)
            return j.get("record", {})
    except Exception as e:
        print("Cloud load failed:", e)
        return None

def cloud_save(data_dict):
    if not JSONBIN_BIN_ID or not JSONBIN_API_KEY:
        return False
    try:
        payload = json.dumps(data_dict).encode()
        req = urllib.request.Request(f"https://api.jsonbin.io/v3/b/{JSONBIN_BIN_ID}", data=payload, method="PUT", headers={"Content-Type": "application/json", "X-Master-Key": JSONBIN_API_KEY})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return True
    except Exception as e:
        print("Cloud save failed:", e)
        return False

def load_reminders():
    # Try cloud first
    cloud = cloud_get()
    if cloud is not None and "reminders" in cloud:
        data = cloud["reminders"]
        for r in data:
            if r.get('time'):
                try:
                    r['time'] = datetime.datetime.fromisoformat(r['time'])
                except:
                    r['time'] = None
        return data
    if os.path.exists(FILE):
        try:
            with open(FILE) as f:
                data = json.load(f)
                for r in data:
                    if r.get('time'):
                        r['time'] = datetime.datetime.fromisoformat(r['time'])
                return data
        except:
            return []
    return []

def save_reminders():
    data = []
    for r in reminders:
        data.append({'text': r['text'], 'time': r['time'].isoformat() if r.get('time') else None, 'notified': r.get('notified', False)})
    # Save to cloud + local
    cloud = cloud_get() or {}
    cloud["reminders"] = data
    # Keep briefing date if it exists in cloud
    if "last_briefing_date" not in cloud:
        if os.path.exists(BRIEF_FILE):
            try:
                with open(BRIEF_FILE) as f:
                    cloud["last_briefing_date"] = json.load(f).get('date')
            except:
                pass
    cloud_save(cloud)
    with open(FILE, 'w') as f:
        json.dump(data, f)

reminders = load_reminders()

def get_weather():
    try:
        url = "https://api.open-meteo.com/v1/forecast?latitude=-26.9033&longitude=27.45727&current=temperature_2m,precipitation,weather_code,wind_speed_10m&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=Africa%2FJohannesburg&forecast_days=1"
        with urllib.request.urlopen(url, timeout=5) as resp:
            j = json.load(resp)
            cur = j['current']; daily = j['daily']; code = cur['weather_code']
            desc = {0:"Clear sky",1:"Mostly clear",2:"Partly cloudy",3:"Overcast",45:"Foggy",51:"Light drizzle",61:"Light rain",63:"Rain",65:"Heavy rain",71:"Light snow",80:"Light showers",95:"Thunderstorm"}.get(code, "Cloudy")
            return f"{desc}, now {cur['temperature_2m']}°C, high {daily['temperature_2m_max'][0]}°C, low {daily['temperature_2m_min'][0]}°C, rain chance {daily['precipitation_probability_max'][0]}%, wind {cur['wind_speed_10m']} km/h"
    except:
        return "Weather unavailable right now."

def do_research(query):
    query = query.strip()
    if not query:
        return "What should I research? Try: research loadshedding"
    parts = []
    sources = []
    try:
        wiki_url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(query)
        req = urllib.request.Request(wiki_url, headers={"User-Agent": "Wendy/1.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            j = json.load(resp)
            if j.get("extract"):
                parts.append(j["extract"][:1200])
                wiki_link = j.get("content_urls", {}).get("desktop", {}).get("page", "#")
                sources.append("<a href='" + wiki_link + "' target='_blank'>Wikipedia</a>")
    except:
        pass
    try:
        ddg_url = "https://api.duckduckgo.com/?q=" + urllib.parse.quote(query) + "&format=json&no_html=1&skip_disambig=1"
        with urllib.request.urlopen(ddg_url, timeout=6) as resp:
            j = json.load(resp)
            if j.get("AbstractText"):
                parts.append(j["AbstractText"][:1200])
                if j.get("AbstractURL"):
                    src_name = j.get("AbstractSource", "Source")
                    src_url = j.get("AbstractURL", "#")
                    sources.append("<a href='" + src_url + "' target='_blank'>" + src_name + "</a>")
            for t in j.get("RelatedTopics", [])[:3]:
                if isinstance(t, dict) and t.get("Text"):
                    parts.append(t["Text"][:400])
    except:
        pass
    if not parts:
        return "I couldn't find much on '" + query + "' right now. Try a simpler term."
    answer = "<b>Research: " + query + "</b><br><br>" + "<br><br>".join(parts)
    if sources:
        answer += "<br><br><b>Sources:</b> " + " | ".join(sources)
    return answer

def get_briefing():
    now = datetime.datetime.now()
    weather = get_weather()
    today = [r for r in reminders if r['time'] and r['time'].date() == now.date()]
    if today:
        rem_text = ". ".join([f"{r['text']} at {r['time'].strftime('%H:%M')}" for r in today])
        rem_part = f"You have {len(today)} reminder{'s' if len(today)>1 else ''} today: {rem_text}."
    else:
        rem_part = "You have no reminders scheduled for today."
    day = now.strftime("%A, %d %B")
    return f"Good morning, sir. Today is {day}. Here is your 07:30 briefing for Parys. Weather: {weather}. {rem_part} Remember to check EskomSePush for loadshedding today. Have a great day, sir."

def should_auto_brief():
    now = datetime.datetime.now()
    if not (now.hour == 7 and 30 <= now.minute < 35):
        return False
    today_str = now.strftime("%Y-%m-%d")
    # Check cloud first
    cloud = cloud_get()
    if cloud is not None and cloud.get("last_briefing_date") == today_str:
        return False
    # Check local file
    if os.path.exists(BRIEF_FILE):
        try:
            with open(BRIEF_FILE) as f:
                if json.load(f).get('date') == today_str:
                    return False
        except:
            pass
    # Save to cloud + local
    cloud = cloud or {}
    cloud["last_briefing_date"] = today_str
    if "reminders" not in cloud:
        # keep reminders in cloud too
        data = []
        for r in reminders:
            data.append({'text': r['text'], 'time': r['time'].isoformat() if r.get('time') else None, 'notified': r.get('notified', False)})
        cloud["reminders"] = data
    cloud_save(cloud)
    with open(BRIEF_FILE, 'w') as f:
        json.dump({'date': today_str}, f)
    return True

HTML = """
<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wendy</title><style>
body{background:#0a0f1e;color:white;font-family:sans-serif;padding:15px}
h1{color:#00d4ff;text-align:center}
#chat{background:#111a2e;border-radius:15px;padding:15px;height:48vh;overflow-y:auto}
.msg{margin:8px 0;padding:10px;border-radius:10px;background:#1e2a44}
input{width:70%;padding:12px;border-radius:10px;border:none}
button{padding:12px;background:#00d4ff;border:none;border-radius:10px;font-weight:bold;margin:2px}
.brief{background:#ffaa00 !important;color:black !important}
.due{background:#ff4444 !important;animation:blink 1s infinite}
@keyframes blink{50%{opacity:0.6}}
</style></head><body>
<h1>🤖 Wendy</h1>
<button onclick="toggleVoice()" id="voiceBtn">🔊 Voice: ON</button>
<button onclick="getBriefing()">☀️ Morning Briefing</button>
<button onclick="startListen()">🎤 Speak (PC)</button>
<select id="voiceSelect" style="padding:10px;border-radius:10px;margin:5px;"></select>
<button onclick="testVoice()">🔊 Test Voice</button>
<div id="chat"></div><br>
<input id="inp" placeholder="e.g. remind me at 17:00 to call mom"><button onclick="send()">Send</button>
<script>
let voiceOn = true;
function toggleVoice(){ voiceOn=!voiceOn; document.getElementById('voiceBtn').innerText=voiceOn?'🔊 Voice: ON':'🔇 Voice: OFF'; if(voiceOn) speak('Voice on, sir.'); }
function speak(text){ 
  if(!voiceOn) return; 
  text=text.replace(/<[^>]*>/g,' '); 
  let u=new SpeechSynthesisUtterance(text); 
  u.rate=1.0; u.pitch=1.1; 
  let sel=document.getElementById('voiceSelect');
  let voices=speechSynthesis.getVoices(); 
  let v=voices[sel.value] || voices[0]; 
  if(v) u.voice=v; 
  speechSynthesis.cancel(); speechSynthesis.speak(u); 
}
function loadVoices(){
  let sel=document.getElementById('voiceSelect');
  let voices=speechSynthesis.getVoices();
  sel.innerHTML='';
  voices.forEach((v,i)=>{
    let o=document.createElement('option');
    o.value=i; o.text=v.name + ' (' + v.lang + ')';
    sel.appendChild(o);
  });
  let idx = voices.findIndex(v=> v.lang==='en-GB' && (v.name.toLowerCase().includes('female') || v.name.includes('Google UK English Female') || v.name.includes('Moira') || v.name.includes('Serena') || v.name.includes('Kate') || v.name.includes('Samantha')));
  if(idx<0) idx = voices.findIndex(v=> v.lang==='en-GB' && v.name.toLowerCase().includes('female'));
  if(idx<0) idx = voices.findIndex(v=> v.lang==='en-GB');
  if(idx<0) idx = voices.findIndex(v=> v.lang.startsWith('en-GB'));
  if(idx>=0) sel.value=idx;
  console.log('Wendy voice:', voices[sel.value]?.name);
}
function testVoice(){ speak('Hello sir. This is my new voice. How do I sound?'); }
speechSynthesis.onvoiceschanged=loadVoices;
setTimeout(loadVoices,500);
let chat=document.getElementById('chat');
function add(t,cls=''){let d=document.createElement('div');d.className='msg '+cls;d.innerHTML=t;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;}
async function send(){ let v=document.getElementById('inp').value; if(!v) return; add('🧑 You: '+v); document.getElementById('inp').value=''; let r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:v})}); let j=await r.json(); add('🤖 Wendy: '+j.reply); speak(j.reply); }
async function getBriefing(){ add('🧑 You: Morning briefing'); let r=await fetch('/briefing'); let j=await r.json(); add('☀️ Wendy Briefing: '+j.reply,'brief'); speak(j.reply); }
function startListen(){ if(!('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)){ alert('Use PC Chrome for voice input'); return; } let Rec=window.SpeechRecognition||window.webkitSpeechRecognition; let rec=new Rec(); rec.lang='en-ZA'; rec.onresult=(e)=>{ document.getElementById('inp').value=e.results[0][0].transcript; send(); }; rec.start(); add('🎤 Listening... speak now'); }
async function check(){
  let r=await fetch('/check'); let j=await r.json();
  j.due.forEach(d=>{ let el=document.createElement('div'); el.className='msg due'; el.innerHTML='⏰ REMINDER: '+d.text; chat.appendChild(el); if(navigator.vibrate) navigator.vibrate([500,200,500]); speak('Reminder! '+d.text); });
  if(j.auto_briefing){
    let el=document.createElement('div'); el.className='msg brief'; el.innerHTML='☀️ AUTO 07:30 BRIEFING: '+j.auto_briefing; chat.appendChild(el);
    if(navigator.vibrate) navigator.vibrate([500,200,500,200,500]);
    speak(j.auto_briefing);
  }
}
setInterval(check,10000);
document.getElementById('inp').addEventListener('keydown',e=>{if(e.key==='Enter') send()});
add('🤖 Wendy: Online. Auto briefing set for 07:30 every morning.');
</script></body></html>
"""

def parse_time(text):
    now = datetime.datetime.now()
    m = re.search(r'in (\d+)\s*(min|minute|hour)', text.lower())
    if m:
        n=int(m.group(1))
        if 'hour' in m.group(2): return now+datetime.timedelta(hours=n)
        return now+datetime.timedelta(minutes=n)
    m = re.search(r'at (\d{1,2}):(\d{2})', text.lower())
    if m:
        t=now.replace(hour=int(m.group(1)),minute=int(m.group(2)),second=0,microsecond=0)
        if t<now: t+=datetime.timedelta(days=1)
        return t
    m = re.search(r'at (\d{1,2})\s*(pm|am)', text.lower())
    if m:
        h=int(m.group(1))
        if m.group(2)=='pm' and h!=12: h+=12
        if m.group(2)=='am' and h==12: h=0
        t=now.replace(hour=h,minute=0,second=0,microsecond=0)
        if t<now: t+=datetime.timedelta(days=1)
        return t
    return None

@app.route('/')
def home(): return render_template_string(HTML)

@app.route('/briefing')
def briefing(): return jsonify({'reply': get_briefing()})

@app.route('/chat', methods=['POST'])
def chat():
    msg=request.json.get('message',''); low=msg.lower()
    if 'briefing' in low or 'morning' in low: return jsonify({'reply': get_briefing()})
    if 'research' in low or 'search for' in low or 'what is' in low or 'tell me about' in low:
        topic = msg
        for word in ['research', 'search for', 'tell me about', 'what is']:
            topic = topic.lower().replace(word, '')
        topic = topic.strip().strip('?')
        return jsonify({'reply': do_research(topic)})
    if 'remind me' in low:
        due_time=parse_time(msg); task=msg
        if ' to ' in msg: task=msg.split(' to ',1)[1]
        if due_time:
            reminders.append({'text':task,'time':due_time,'notified':False}); save_reminders()
            return jsonify({'reply': f"Reminder set for {due_time.strftime('%H:%M')}. {task}. I will alert you then."})
        else:
            reminders.append({'text':task,'time':None,'notified':True}); save_reminders()
            return jsonify({'reply': f"Saved. {task}"})
    if 'my reminders' in low:
        if not reminders: return jsonify({'reply':'No reminders yet.'})
        out="<br>".join([f"• {r['text']} {'at '+r['time'].strftime('%H:%M') if r['time'] else ''}" for r in reminders])
        return jsonify({'reply': out})
    if 'clear reminders' in low or 'delete reminders' in low:
        reminders.clear(); save_reminders(); return jsonify({'reply':'All reminders cleared.'})
    if 'hello' in low or 'hi' in low: return jsonify({'reply':'Hello sir. How can I assist you today?'})
    return jsonify({'reply':"Got it. Try: remind me at 17:00 to call mom"})

@app.route('/check')
def check():
    now=datetime.datetime.now(); due=[]; changed=False
    for r in reminders:
        if r['time'] and not r['notified'] and now>=r['time']:
            r['notified']=True; due.append(r); changed=True
    if changed: save_reminders()
    auto = get_briefing() if should_auto_brief() else None
    return jsonify({'due':due, 'auto_briefing': auto})

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
