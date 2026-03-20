"""
River Guardian Uttarakhand – ENHANCED MULTI-PAGE v4.0
======================================================
Pages:
  🌊 Page 1: River Guardian  — sensors, WQI, AI, trends, alerts
  📷 Page 2: Camera Turbidity — v2.1 FIXED + AUTO BASELINE + INSTANT TELEGRAM

NEW in v4.0 (Camera Turbidity):
  ✅ Auto Scientific Baseline — distilled/mineral water ke scientific NTU values
     se baseline automatically set hoti hai at startup. User ko manually set nahi
     karna, but wo override bhi kar sakta hai apni clean water se.
  ✅ Instant Telegram — har photo analyze hone ke baad AUTOMATICALLY Telegram
     pe full report jaati hai. Button dabane ki zaroorat nahi!
  ✅ Smart Status Alert — agar paani "Slightly Turbid" ya worse ho toh RED ALERT
     Telegram pe jaata hai with 🚨 prefix
  ✅ Comparison Panel — baseline vs current reading side-by-side
  ✅ Auto-save to history — har reading automatically save hoti hai
  ✅ Daily summary Telegram — sidebar button se din bhar ki summary bhej sakte ho

Run:
    pip install streamlit pandas numpy joblib scikit-learn folium streamlit-folium plotly pillow requests
    streamlit run river_guardian_multipage.py
"""

import streamlit as st
import pandas as pd
import numpy as np
import joblib
import os
import time
import json
from datetime import datetime, timedelta
import folium
from streamlit_folium import st_folium
from folium.plugins import MarkerCluster, HeatMap
import requests
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LinearRegression
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from PIL import Image

# ══════════════════════════════════════════════════════════════════════════════
#  SHARED CONSTANTS
# ══════════════════════════════════════════════════════════════════════════════
TELEGRAM_TOKEN = "8577163736:AAFeBhxq4KdjUEx0eOjm2P8Q2CHRpvzLbGM"
CHAT_ID        = "6325849906"
HISTORY_FILE   = "river_history.csv"
ALERT_LOG_FILE = "alert_log.json"
ALERT_COOLDOWN = 30

# ── Scientific baseline values for "pure/clean" water ──────────────────────
# Distilled water NTU ≈ 0.1–0.5, Mineral water ≈ 0.2–1.0
# We use 0.8 as a reasonable "clean tap water" auto-baseline
SCIENTIFIC_BASELINE = {
    "ntu":         0.8,     # WHO standard drinking water < 1 NTU
    "scatter":     2.1,     # low scatter = very clear
    "blue_ratio":  34.2,    # clean water has balanced RGB after WB
    "color_dev":   1.4,     # near-zero deviation = pure
    "brightness":  185.0,   # bright but not overexposed
    "grade":       "Crystal Clear",
    "color":       "#00c864",
    "source":      "Scientific (WHO Standard)",
    "set_at":      "App Startup",
}

RIVERS = {
    "Ganga": {
        "color": "#1E90FF",
        "path": [(30.9833,78.9167),(30.7346,78.4439),(30.3784,78.4803),(30.1460,78.5980),(30.0872,78.2681),(29.9457,78.1642)],
        "fixed_sensor": {"name":"New Tehri Dam","lat":30.3784,"lon":78.4803},
        "cities": {"Gangotri":(30.9833,78.9167),"Uttarkashi":(30.7346,78.4439),"New Tehri":(30.3784,78.4803),"Devprayag":(30.1460,78.5980),"Rishikesh":(30.0872,78.2681),"Haridwar":(29.9457,78.1642)},
        "critical_level": 4.5, "description": "India's holiest river – source at Gangotri glacier"
    },
    "Yamuna": {
        "color": "#32CD32",
        "path": [(31.0167,78.4333),(30.7200,77.9800),(30.4400,77.7500),(30.1200,77.5200),(29.9600,77.5500)],
        "fixed_sensor": {"name":"Dakpathar Barrage","lat":30.4400,"lon":77.7500},
        "cities": {"Yamunotri":(31.0167,78.4333),"Barkot":(30.7200,77.9800),"Dakpathar":(30.4400,77.7500),"Paonta Sahib":(30.1200,77.5200),"Kalsi":(29.9600,77.5500)},
        "critical_level": 4.0, "description": "Yamuna – second largest tributary of Ganga"
    },
    "Alaknanda": {
        "color": "#FF8C00",
        "path": [(30.7400,79.3167),(30.5900,79.2500),(30.3900,79.1200),(30.2100,78.9700),(30.1460,78.5980)],
        "fixed_sensor": {"name":"Vishnuprayag Dam","lat":30.5900,"lon":79.2500},
        "cities": {"Badrinath":(30.7400,79.3167),"Joshimath":(30.5500,79.5600),"Vishnuprayag":(30.5900,79.2500),"Nandprayag":(30.3900,79.1200),"Rudraprayag":(30.2100,78.9700),"Devprayag":(30.1460,78.5980)},
        "critical_level": 4.8, "description": "Alaknanda – main headwater stream of Ganga"
    },
    "Bhagirathi": {
        "color": "#DA70D6",
        "path": [(30.9833,78.9167),(30.8000,78.8000),(30.5500,78.7200),(30.3784,78.4803),(30.1460,78.5980)],
        "fixed_sensor": {"name":"Maneri Bhali Dam","lat":30.5500,"lon":78.7200},
        "cities": {"Gangotri":(30.9833,78.9167),"Harsil":(30.8000,78.8000),"Uttarkashi":(30.7346,78.4439),"Maneri":(30.5500,78.7200),"Tehri":(30.3784,78.4803)},
        "critical_level": 4.2, "description": "Bhagirathi – the 'other' Ganga headstream"
    }
}

SHARED_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;600;700&family=JetBrains+Mono:wght@400;600&display=swap');
html,body,[class*="css"]{font-family:'Space Grotesk',sans-serif;}
.main{background:linear-gradient(135deg,#0a0f1e 0%,#0d1a2b 50%,#0a1628 100%);}
.alert-critical{background:linear-gradient(135deg,rgba(255,50,50,0.15),rgba(200,0,0,0.08));border:1px solid rgba(255,80,80,0.5);border-left:4px solid #ff3232;border-radius:12px;padding:16px;margin:8px 0;animation:pulse 2s infinite;}
@keyframes pulse{0%,100%{box-shadow:0 0 0 0 rgba(255,50,50,0.4);}50%{box-shadow:0 0 12px 4px rgba(255,50,50,0.2);}}
.wqi-badge{font-family:'JetBrains Mono',monospace;font-size:2.4rem;font-weight:700;padding:8px 24px;border-radius:50px;display:inline-block;}
.wqi-good{background:rgba(0,200,100,0.2);color:#00c864;border:2px solid #00c864;}
.wqi-medium{background:rgba(255,200,0,0.2);color:#ffc800;border:2px solid #ffc800;}
.wqi-poor{background:rgba(255,100,0,0.2);color:#ff6400;border:2px solid #ff6400;}
.wqi-bad{background:rgba(255,40,40,0.2);color:#ff2828;border:2px solid #ff2828;}
div[data-testid="stMetric"]{background:rgba(0,180,216,0.06);border:1px solid rgba(0,180,216,0.18);border-radius:12px;padding:12px 16px;}
div[data-testid="stMetric"] label{color:rgba(160,200,230,0.8)!important;font-size:0.75rem;letter-spacing:0.08em;text-transform:uppercase;}
div[data-testid="stMetric"] div[data-testid="metric-container"]>div{color:#e0f4ff!important;}
.stButton>button{background:linear-gradient(135deg,#0077b6,#00b4d8);color:white;border:none;border-radius:10px;font-family:'Space Grotesk',sans-serif;font-weight:600;transition:all 0.25s;}
.stButton>button:hover{background:linear-gradient(135deg,#00b4d8,#90e0ef);color:#001d2e;transform:scale(1.02);}
h1,h2,h3{color:#90e0ef!important;}
h1{font-size:2rem!important;font-weight:700!important;}
.stSidebar{background:rgba(5,15,30,0.95)!important;border-right:1px solid rgba(0,180,216,0.2);}
.stTabs [data-baseweb="tab"]{font-family:'Space Grotesk',sans-serif;font-weight:600;color:rgba(144,224,239,0.6);}
.stTabs [aria-selected="true"]{color:#00b4d8!important;border-bottom:2px solid #00b4d8!important;}
.info-box{background:rgba(0,180,216,0.08);border:1px solid rgba(0,180,216,0.2);border-radius:10px;padding:12px 16px;margin:6px 0;font-size:0.85rem;color:#b0d4e8;}
.status-safe{background:rgba(0,200,100,0.12);border:1px solid rgba(0,200,100,0.4);border-left:4px solid #00c864;border-radius:10px;padding:14px;}
.status-warn{background:rgba(255,200,0,0.12);border:1px solid rgba(255,200,0,0.4);border-left:4px solid #ffc800;border-radius:10px;padding:14px;}
.status-danger{background:rgba(255,50,50,0.12);border:1px solid rgba(255,50,50,0.4);border-left:4px solid #ff3232;border-radius:10px;padding:14px;animation:pulse 2s infinite;}
.baseline-card{background:rgba(0,180,216,0.08);border:1px solid rgba(0,180,216,0.25);border-radius:12px;padding:14px 16px;margin-bottom:12px;}
.compare-row{display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid rgba(255,255,255,0.06);font-size:0.82rem;}
.tg-sent{background:rgba(0,200,100,0.15);border:1px solid rgba(0,200,100,0.3);border-radius:8px;padding:8px 14px;font-size:0.82rem;color:#00c864;margin-top:8px;}
.tg-fail{background:rgba(255,50,50,0.12);border:1px solid rgba(255,50,50,0.3);border-radius:8px;padding:8px 14px;font-size:0.82rem;color:#ff5050;margin-top:8px;}
</style>
"""

# ══════════════════════════════════════════════════════════════════════════════
#  SHARED HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def send_telegram(text, silent=False):
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            data={"chat_id":CHAT_ID,"text":text,"parse_mode":"Markdown","disable_notification":silent},
            timeout=12
        )
        return r.status_code == 200 and r.json().get("ok", False)
    except:
        return False

def should_send_alert(alert_type, river="cam"):
    try:
        log = {}
        if os.path.exists(ALERT_LOG_FILE):
            with open(ALERT_LOG_FILE) as f: log = json.load(f)
        key = f"{river}_{alert_type}"
        if key in log and datetime.now() - datetime.fromisoformat(log[key]) < timedelta(minutes=ALERT_COOLDOWN):
            return False
        log[key] = datetime.now().isoformat()
        with open(ALERT_LOG_FILE,"w") as f: json.dump(log, f)
        return True
    except:
        return True

def calculate_wqi(pH,do_mg,turbidity,tds,temp,nitrate=1.0,fecal=0.0):
    do_s=min(100,max(0,(do_mg/7.5)*100)); ph_s=max(0,100-abs(pH-7.0)*18)
    tu_s=max(0,100-(turbidity**0.7)*16); td_s=max(0,100-(tds/1000)*100)
    tm_s=max(0,100-abs(temp-20)*4);     fc_s=max(0,100-fecal*5)
    w={"do":0.18,"ph":0.11,"turb":0.20,"tds":0.08,"temp":0.10,"fecal":0.16}
    wqi=min(100,max(0,(do_s*w["do"]+ph_s*w["ph"]+tu_s*w["turb"]+td_s*w["tds"]+tm_s*w["temp"]+fc_s*w["fecal"])/sum(w.values())*1.27))
    if wqi>=71: g,c="Good","wqi-good"
    elif wqi>=51: g,c="Medium","wqi-medium"
    elif wqi>=26: g,c="Poor","wqi-poor"
    else: g,c="Very Poor","wqi-bad"
    return {"wqi":round(wqi,1),"grade":g,"css":c,"sub_scores":{"DO":round(do_s),"pH":round(ph_s),"Turbidity":round(tu_s),"TDS":round(td_s),"Temp":round(tm_s)}}

@st.cache_resource
def get_pollution_model():
    np.random.seed(7); n=2000
    srcs=["Industrial","Agricultural Runoff","Sewage/Urban","Natural/Glacial","Clean"]; X,y=[],[]
    for _ in range(n):
        s=np.random.choice(srcs,p=[0.15,0.2,0.25,0.2,0.2])
        if s=="Industrial": X.append([np.random.uniform(3,6.5),np.random.uniform(10,25),np.random.uniform(800,2000),np.random.uniform(1,4)])
        elif s=="Agricultural Runoff": X.append([np.random.uniform(6,8),np.random.uniform(8,20),np.random.uniform(300,700),np.random.uniform(10,30)])
        elif s=="Sewage/Urban": X.append([np.random.uniform(5.5,7.5),np.random.uniform(15,30),np.random.uniform(600,1500),np.random.uniform(2,6)])
        elif s=="Natural/Glacial": X.append([np.random.uniform(7,8.5),np.random.uniform(0.5,4),np.random.uniform(50,200),np.random.uniform(7,12)])
        else: X.append([np.random.uniform(6.8,8.2),np.random.uniform(1,4),np.random.uniform(100,400),np.random.uniform(7,10)])
        y.append(s)
    clf=GradientBoostingClassifier(n_estimators=120,max_depth=5,random_state=42); clf.fit(X,y); return clf,srcs

@st.cache_resource
def get_safety_model():
    p="river_model_v2.pkl"
    if os.path.exists(p): return joblib.load(p)
    np.random.seed(42); n=2000
    df=pd.DataFrame({"pH":np.random.normal(7.4,0.65,n).clip(5,9.5),"Turbidity":np.random.lognormal(0.7,0.6,n).clip(0.5,25),
                     "TDS":np.random.normal(310,130,n).clip(50,1800),"DO":np.random.normal(7.0,1.5,n).clip(2,12),"Temp":np.random.normal(18,5,n).clip(5,35)})
    df["Safe"]=((df["pH"].between(6.5,8.5))&(df["Turbidity"]<=5)&(df["TDS"]<=500)&(df["DO"]>=5.0)).astype(int)
    clf=RandomForestClassifier(n_estimators=200,max_depth=12,random_state=42); clf.fit(df[["pH","Turbidity","TDS","DO","Temp"]],df["Safe"])
    joblib.dump(clf,p); return clf

def detect_anomaly(history,thr=2.5):
    if len(history)<4: return None
    r=history[-4:]
    for k in ["Avg DO","pH"]:
        v=[h[k] for h in r]; mn=np.mean(v[:-1]); sd=max(np.std(v[:-1]),0.05); z=(v[-1]-mn)/sd
        if abs(z)>thr: return {"param":k.replace("Avg ",""),"z":round(z,2),"current":round(v[-1],2),"baseline":round(mn,2),"direction":"drop" if z<0 else "spike"}
    return None

def save_history(history,river):
    try:
        df_n=pd.DataFrame([{"river":river,**h} for h in history[-50:]])
        df_c=pd.concat([pd.read_csv(HISTORY_FILE),df_n]).drop_duplicates(subset=["river","time"],keep="last").tail(500) if os.path.exists(HISTORY_FILE) else df_n
        df_c.to_csv(HISTORY_FILE,index=False)
    except: pass

def load_history(river):
    try:
        if os.path.exists(HISTORY_FILE):
            df=pd.read_csv(HISTORY_FILE); return df[df["river"]==river].tail(30).drop(columns=["river"],errors="ignore").to_dict("records")
    except: pass
    return []

def make_sensors(river_data,mlat,mlon,mdo,mtemp,mbat):
    s=[]; fs=river_data["fixed_sensor"]
    s.append({"id":"FIX-01","lat":fs["lat"],"lon":fs["lon"],"battery":96.0,"DO":7.9,"temp":16.8,"pH":7.3,"turbidity":2.1,"fixed":True,"type":"Fixed","city":fs["name"],"uptime_h":0.0,"installed":datetime.now().strftime("%Y-%m-%d"),"depth_m":2.5,"signal_db":-58})
    for i,(cn,(clat,clon)) in enumerate(river_data["cities"].items(),1):
        for sub in ["A","B"]:
            sg=1 if sub=="A" else -1
            s.append({"id":f"SEN-{i:02d}{sub}","lat":clat+sg*np.random.uniform(0.003,0.007),"lon":clon+sg*np.random.uniform(0.004,0.009),
                      "battery":float(np.random.randint(78,98)),"DO":float(np.random.uniform(5.5,9.8)),"temp":float(np.random.uniform(12,26)),
                      "pH":float(np.random.uniform(6.8,8.2)),"turbidity":float(np.random.uniform(1.0,8.0)),"fixed":False,"type":"Float",
                      "city":cn,"uptime_h":0.0,"installed":datetime.now().strftime("%Y-%m-%d"),"depth_m":round(float(np.random.uniform(0.5,3.5)),1),"signal_db":int(np.random.randint(-80,-50))})
    s.append({"id":"MOBILE-01","lat":mlat,"lon":mlon,"DO":mdo,"temp":mtemp,"battery":float(mbat),"pH":7.1,"turbidity":3.5,"fixed":False,"type":"Mobile","city":"Field/Mobile","uptime_h":0.0,"installed":datetime.now().strftime("%Y-%m-%d"),"depth_m":0.3,"signal_db":-55})
    return s

def update_sensors(sensors):
    for x in sensors:
        x["uptime_h"]=round(x.get("uptime_h",0)+(15/3600),4)
        if x.get("fixed"):
            for k,r,lo,hi in [("DO",(-.12,.12),4.0,10.5),("temp",(-.2,.3),10,29),("pH",(-.03,.03),6.5,8.5),("turbidity",(-.15,.15),0.5,5.0)]:
                x[k]=float(np.clip(x[k]+np.random.uniform(*r),lo,hi))
            x["battery"]=float(np.clip(x["battery"]+np.random.uniform(-.02,.04),85,99))
            x["signal_db"]=int(np.clip(x.get("signal_db",-58)+np.random.randint(-1,2),-70,-45)); continue
        if x.get("type")=="Mobile": x["signal_db"]=int(np.clip(x.get("signal_db",-55)+np.random.randint(-2,3),-90,-35)); continue
        x["lat"]+=np.random.uniform(-.004,.004); x["lon"]+=np.random.uniform(-.005,.005)
        x["battery"]=float(np.clip(x["battery"]-np.random.uniform(0,.04),10,99))
        for k,r,lo,hi in [("DO",(-.22,.20),2.5,11.0),("temp",(-.5,.6),8,34),("pH",(-.05,.05),5.5,9.0),("turbidity",(-.35,.55),0.5,25)]:
            x[k]=float(np.clip(x[k]+np.random.uniform(*r),lo,hi))
        x["signal_db"]=int(np.clip(x.get("signal_db",-65)+np.random.randint(-3,4),-90,-40))
    return sensors

def sensor_status(row):
    b,d,t,p=float(row.get("battery",100)),float(row.get("DO",7)),float(row.get("temp",20)),float(row.get("pH",7))
    if b<20 or d<3.5: return "Critical","🔴"
    if d<5.5 or t>29 or t<11 or p<6.5 or p>8.5: return "Warning","🟠"
    return "Normal","🟢"

def train_trend_model(history):
    if len(history)<5: return None
    X,y=[],[]
    for i in range(len(history)-1):
        X.append([history[i]["Avg DO"],history[i]["Avg Temp"],history[i]["pH"],history[i]["TDS"]]); y.append(history[i+1]["Avg DO"])
    m=LinearRegression(); m.fit(X,y); return m

# ══════════════════════════════════════════════════════════════════════════════
#  TURBIDITY ENGINE v2.1 (fixed)
# ══════════════════════════════════════════════════════════════════════════════

def _wb(arr):
    R,G,B=arr[:,:,0],arr[:,:,1],arr[:,:,2]; avg=(np.mean(R)+np.mean(G)+np.mean(B))/3+1e-5
    o=arr.copy()
    o[:,:,0]=np.clip(R*(avg/(np.mean(R)+1e-5)),0,255)
    o[:,:,1]=np.clip(G*(avg/(np.mean(G)+1e-5)),0,255)
    o[:,:,2]=np.clip(B*(avg/(np.mean(B)+1e-5)),0,255)
    return o.astype(np.float32)

def _roi(arr,frac=0.55):
    h,w=arr.shape[:2]; my,mx=int(h*(1-frac)/2),int(w*(1-frac)/2)
    return arr[my:h-my,mx:w-mx]

def analyze_turbidity(pil_image, baseline=None, roi_frac=0.55, apply_wb=True):
    arr=np.array(pil_image.convert("RGB").resize((400,300),Image.LANCZOS),dtype=np.float32)
    if apply_wb: arr=_wb(arr)
    roi=_roi(arr,roi_frac); R,G,B=roi[:,:,0],roi[:,:,1],roi[:,:,2]
    brightness=float(np.mean((R+G+B)/3))
    lum=0.299*R+0.587*G+0.114*B; local_std=float(np.std(lum))
    scatter=max(0.0,75.0-local_std)
    total=np.mean(R)+np.mean(G)+np.mean(B)+1e-5
    blue=float(np.mean(B)/total)
    cdev=float(np.std([np.mean(R)/total,np.mean(G)/total,np.mean(B)/total])*300)
    trans=float(np.clip(brightness/200,0,1))
    raw=scatter*2.2+cdev*1.8+max(0,(0.38-blue))*120+max(0,(1-trans))*25
    if baseline:
        raw=max(0.0, raw - baseline.get("ntu",0)*0.80)
    ntu=round(float(np.clip(raw,0,1000)),1)
    clarity=round(max(0,100-ntu/10),1)
    bok=1.0 if 60<brightness<220 else 0.5
    sok=1.0 if scatter>5 or cdev>5 else 0.6
    conf=round((bok*0.5+sok*0.5)*100)
    if ntu<5:    g,c,e,a="Crystal Clear","#00c864","💎","✅ Bahut saaf! WHO limit ke andar."
    elif ntu<25: g,c,e,a="Clean","#4dd88a","✅","✅ Saaf paani. Standard filtration ke baad safe."
    elif ntu<60: g,c,e,a="Slightly Turbid","#ffc800","⚠️","⚠️ Thodi turbidity. Filtration zaroori."
    elif ntu<150:g,c,e,a="Moderately Turbid","#ff8c00","🚫","🚫 Suspended particles. Treatment required."
    elif ntu<400:g,c,e,a="High Turbidity","#ff4500","⛔","⛔ Industrial/sewage possible. Do NOT use."
    else:        g,c,e,a="Heavily Polluted","#ff2828","☠️","☠️ Severely polluted. Avoid contact."
    ar,ag,ab=int(np.mean(R)),int(np.mean(G)),int(np.mean(B))
    return {
        "ntu":ntu,"clarity":clarity,"grade":g,"color":c,"emoji":e,"advice":a,"confidence":conf,
        "sub_scores":{
            "Clarity":round(min(100,max(0,100-scatter*1.2))),
            "Color Purity":round(min(100,max(0,100-cdev*3))),
            "Blue Ratio":round(min(100,blue*303)),
            "Transmission":round(min(100,trans*100)),
            "Brightness":round(min(100,bok*100)),
        },
        "avg_rgb":(ar,ag,ab),"hex_color":f"#{ar:02x}{ag:02x}{ab:02x}",
        "brightness":round(brightness,1),"scatter":round(scatter,1),
        "blue_ratio":round(blue*100,1),"color_dev":round(cdev,1),
        "timestamp":datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

def build_telegram_message(res, baseline, river_name=None, reading_no=None):
    """Full detailed Telegram message build karta hai."""
    is_alert = res['ntu'] >= 25  # Slightly turbid ya worse = alert
    prefix = "🚨 *WATER ALERT*" if is_alert else "📷 *Water Status Report*"
    river_line = f"🌊 River: *{river_name}*\n" if river_name else ""
    reading_line = f"📊 Reading #{reading_no}\n" if reading_no else ""
    bl_src = baseline.get("source","Unknown") if baseline else "None"
    ntu_change = ""
    if baseline:
        diff = round(res['ntu'] - baseline.get("ntu",0), 1)
        arrow = "⬆️" if diff > 0 else "⬇️"
        ntu_change = f"   {arrow} Change from baseline: *{diff:+.1f} NTU*\n"

    msg = (
        f"{prefix}\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"{river_line}"
        f"{reading_line}"
        f"⏰ {res['timestamp']}\n\n"
        f"💧 *TURBIDITY RESULT*\n"
        f"   {res['emoji']} NTU: *{res['ntu']}*\n"
        f"{ntu_change}"
        f"   🔬 Grade: *{res['grade']}*\n"
        f"   🌊 Clarity: *{res['clarity']}%*\n"
        f"   🎯 Confidence: *{res['confidence']}%*\n\n"
        f"📋 *PARAMETER SCORES*\n"
        + "\n".join([f"   • {k}: {v}/100" for k,v in res['sub_scores'].items()])
        + f"\n\n🎨 *WATER COLOR*\n"
        f"   RGB: ({res['avg_rgb'][0]}, {res['avg_rgb'][1]}, {res['avg_rgb'][2]})\n"
        f"   Hex: {res['hex_color']}\n\n"
        f"📌 *BASELINE*\n"
        f"   Source: {bl_src}\n"
        f"   Baseline NTU: {baseline.get('ntu','N/A') if baseline else 'N/A'}\n\n"
        f"💬 *ADVICE*\n"
        f"   {res['advice']}\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"_River Guardian v4.0 • Auto Report_"
    )
    return msg, is_alert

def send_auto_telegram(res, baseline, reading_no, river_name=None):
    """Auto-send Telegram after every analysis. Returns (success, is_alert)."""
    msg, is_alert = build_telegram_message(res, baseline, river_name, reading_no)
    success = send_telegram(msg)
    return success, is_alert


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 1: RIVER GUARDIAN 🌊
# ══════════════════════════════════════════════════════════════════════════════

def page_river_guardian():
    st.markdown(SHARED_CSS, unsafe_allow_html=True)
    safety_model=get_safety_model(); pollution_model,_=get_pollution_model()

    with st.sidebar:
        st.markdown("### 🌊 River Guardian v4.0")
        st.markdown("---")
        river=st.selectbox("🏞️ Select River",list(RIVERS.keys()))
        river_data=RIVERS[river]
        city=st.selectbox("📍 City / Station",list(river_data["cities"].keys()))
        lat,lon=river_data["cities"][city]
        st.markdown(f"<div class='info-box'>📖 {river_data['description']}</div>",unsafe_allow_html=True)
        st.markdown("---")
        st.subheader("🧪 Manual Readings")
        c1,c2=st.columns(2)
        with c1:
            pH=st.slider("pH",0.0,14.0,7.2,0.1); turbidity=st.slider("Turbidity (NTU)",0.0,20.0,2.5,0.5); tds=st.slider("TDS (mg/L)",0,2000,280,10)
        with c2:
            temp=st.slider("Temp (°C)",0,45,18,1); do=st.slider("DO (mg/L)",0.0,15.0,7.2,0.2); nitrate=st.slider("Nitrate (mg/L)",0.0,50.0,1.0,0.5)
        st.markdown("---"); st.subheader("📱 Mobile Sensor")
        mobile_lat=st.number_input("Latitude",value=float(lat),format="%.6f")
        mobile_lon=st.number_input("Longitude",value=float(lon),format="%.6f")
        mobile_do=st.slider("Mobile DO (mg/L)",0.0,15.0,7.2)
        mobile_temp=st.slider("Mobile Temp (°C)",0,45,18)
        mobile_battery=st.slider("Mobile Battery (%)",0,100,90)
        st.markdown("---"); st.subheader("⚙️ Controls")
        auto=st.checkbox("🔄 Auto-refresh (15 sec)",value=False)
        show_heatmap=st.checkbox("🌡️ Show DO Heatmap",value=False)
        if st.button("🔄 Refresh Now"): st.rerun()
        st.markdown("---"); st.subheader("📬 Telegram Test")
        if st.button("📤 Test Alert"):
            msg=f"✅ *River Guardian Test*\nRiver: *{river}* | Station: *{city}*\nTime: {datetime.now().strftime('%Y-%m-%d %H:%M')}\npH: {pH} | DO: {do} mg/L | Temp: {temp}°C"
            st.success("✅ Bhej diya!") if send_telegram(msg) else st.error("❌ Nahi gaya")

    if "sensors" not in st.session_state or st.session_state.get("last_river")!=river:
        st.session_state.sensors=make_sensors(river_data,mobile_lat,mobile_lon,mobile_do,mobile_temp,mobile_battery)
        st.session_state.last_river=river; st.session_state.history=load_history(river)
        st.session_state.alert_sent=False; st.session_state.mobile_track=[]

    if auto: time.sleep(15); st.session_state.sensors=update_sensors(st.session_state.sensors); st.rerun()
    st.session_state.sensors=update_sensors(st.session_state.sensors)
    df=pd.DataFrame(st.session_state.sensors)
    df["status"],df["emoji"]=zip(*df.apply(sensor_status,axis=1))
    st.session_state.mobile_track.append((mobile_lat,mobile_lon))
    if len(st.session_state.mobile_track)>50: st.session_state.mobile_track.pop(0)

    crit=len(df[df["status"]=="Critical"]); warn=len(df[df["status"]=="Warning"])
    if crit>0 and should_send_alert("critical_sensors",river):
        send_telegram(f"🚨 *DANGER* 🚨\nRiver: *{river}* | {crit} critical sensors\n⏰ {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    st.session_state.history.append({"time":datetime.now().strftime("%H:%M:%S"),"Avg DO":round(df["DO"].mean(),2),"Avg Temp":round(df["temp"].mean(),2),"pH":pH,"TDS":tds,"Turbidity":turbidity})
    if len(st.session_state.history)>30: st.session_state.history.pop(0)
    save_history(st.session_state.history,river)
    anomaly=detect_anomaly(st.session_state.history)
    if anomaly and should_send_alert(f"anomaly_{anomaly['param']}",river):
        send_telegram(f"⚠️ *ANOMALY* – {river}\n{anomaly['param']}: {anomaly['current']} vs {anomaly['baseline']} (Z={anomaly['z']})")

    st.markdown(f"# 💧 River Guardian – *{river}* at {city}")
    st.caption(f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Sensors: {len(df)} | Auto: {'ON ✅' if auto else 'OFF'}")
    if crit>0: st.markdown(f"<div class='alert-critical'>🚨 <b>CRITICAL:</b> {crit} sensor(s) in danger zone on <b>{river}</b>!</div>",unsafe_allow_html=True)
    if anomaly: st.warning(f"⚠️ **Anomaly** – {anomaly['param']} {anomaly['direction']}! Current: {anomaly['current']} vs {anomaly['baseline']} (Z={anomaly['z']})")

    k1,k2,k3,k4,k5,k6=st.columns(6)
    k1.metric("🔴 Critical",crit); k2.metric("🟠 Warning",warn); k3.metric("🟢 Normal",len(df[df["status"]=="Normal"]))
    k4.metric("💧 Avg DO",f"{df['DO'].mean():.1f} mg/L",delta=f"{df['DO'].mean()-river_data['critical_level']:.1f} above crit")
    k5.metric("🌡️ Avg Temp",f"{df['temp'].mean():.1f} °C"); k6.metric("🔋 Avg Battery",f"{df['battery'].mean():.0f}%")
    st.markdown("---")

    t1,t2,t3,t4,t5,t6,t7=st.tabs(["🗺️ Live Map","🧪 WQI Analysis","🤖 AI Predictions","📈 Trends","🚨 Alerts Log","📋 Sensor Table","🔍 Sensor Cards"])

    with t1:
        st.subheader(f"Live Sensor Map – {river}")
        m=folium.Map(location=[lat,lon],zoom_start=10,tiles="CartoDB dark_matter")
        folium.PolyLine(river_data["path"],color=river_data["color"],weight=6,opacity=0.85).add_to(m)
        fs=river_data["fixed_sensor"]; folium.Marker([fs["lat"],fs["lon"]],popup=folium.Popup(f"<b>{fs['name']}</b>",max_width=200),icon=folium.Icon(color="blue",icon="tint",prefix="fa")).add_to(m)
        if len(st.session_state.mobile_track)>1: folium.PolyLine(st.session_state.mobile_track,color="#ffff00",weight=3,dash_array="6 4").add_to(m)
        for cn,(clat,clon) in river_data["cities"].items(): folium.CircleMarker([clat,clon],radius=5,color="white",fill=True,fill_opacity=0.5,tooltip=cn).add_to(m)
        if show_heatmap: HeatMap([[r["lat"],r["lon"],r["DO"]/11] for _,r in df.iterrows()],radius=40,blur=25).add_to(m)
        cl=MarkerCluster().add_to(m); cm2={"Critical":"red","Warning":"orange","Normal":"green"}
        for _,row in df.iterrows():
            ph=f"<div style='font-family:monospace'><b>{row['id']}</b><br>{row['emoji']} {row['status']}<br>DO:{row['DO']:.2f} pH:{row.get('pH',7):.1f} Turb:{row.get('turbidity',0):.1f}<br>Bat:{row['battery']}%</div>"
            folium.CircleMarker([row["lat"],row["lon"]],radius=9,color=cm2[row["status"]],fill=True,fill_opacity=0.85,popup=folium.Popup(ph,max_width=200)).add_to(cl)
        folium.LayerControl().add_to(m); st_folium(m,width=1100,height=540)

    with t2:
        wqi=calculate_wqi(pH,do,turbidity,tds,temp,nitrate)
        cw,cs=st.columns([1,2])
        with cw:
            st.markdown(f"<div style='text-align:center;padding:32px 0;'><div style='color:rgba(160,200,230,0.7);font-size:0.85rem;text-transform:uppercase;margin-bottom:12px;'>WQI Score</div><div class='wqi-badge {wqi['css']}'>{wqi['wqi']}</div><div style='color:rgba(200,220,240,0.9);font-size:1.1rem;margin-top:16px;font-weight:600;'>Grade: {wqi['grade']}</div></div>",unsafe_allow_html=True)
            fr="HIGH" if turbidity>15 or tds>800 else "MEDIUM" if turbidity>7 or tds>500 else "LOW"
            st.markdown(f"<div class='info-box'>🌊 Flood Risk: {'🔴' if fr=='HIGH' else '🟠' if fr=='MEDIUM' else '🟢'} <b>{fr}</b></div>",unsafe_allow_html=True)
        with cs:
            sub=wqi["sub_scores"]; cc=["#00b4d8" if v>=70 else "#ffc800" if v>=40 else "#ff3232" for v in sub.values()]
            fig=go.Figure(go.Bar(x=list(sub.keys()),y=list(sub.values()),marker_color=cc,text=[str(v) for v in sub.values()],textposition="outside"))
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#90e0ef"),yaxis=dict(range=[0,120],showgrid=True,gridcolor="rgba(255,255,255,0.05)"),xaxis=dict(showgrid=False),height=280,margin=dict(t=10,b=10),showlegend=False); st.plotly_chart(fig,use_container_width=True)
        fg=go.Figure(go.Indicator(mode="gauge+number+delta",value=wqi["wqi"],title={"text":"WQI Score","font":{"color":"#90e0ef"}},
            gauge={"axis":{"range":[0,100],"tickcolor":"#90e0ef"},"bar":{"color":"#00b4d8"},
                   "steps":[{"range":[0,25],"color":"rgba(255,50,50,0.3)"},{"range":[25,50],"color":"rgba(255,150,0,0.3)"},{"range":[50,70],"color":"rgba(255,200,0,0.25)"},{"range":[70,100],"color":"rgba(0,200,100,0.25)"}],
                   "threshold":{"line":{"color":"white","width":2},"value":71}},number={"font":{"color":"#e0f4ff"},"suffix":" / 100"}))
        fg.update_layout(paper_bgcolor="rgba(0,0,0,0)",font={"color":"#90e0ef"},height=280,margin=dict(t=20,b=10,l=20,r=20)); st.plotly_chart(fg,use_container_width=True)

    with t3:
        ac,bc=st.columns(2)
        with ac:
            ps=safety_model.predict([[pH,turbidity,tds,do,temp]])[0]; pb=safety_model.predict_proba([[pH,turbidity,tds,do,temp]])[0][1]*100
            st.markdown("##### Water Safety"); (st.success if ps==1 else st.error)(f"{'✅ SAFE' if ps==1 else '❌ UNSAFE'} — {'Confidence' if ps==1 else 'Risk'}: {pb if ps==1 else 100-pb:.1f}%")
            fig=go.Figure(go.Bar(x=["Safe","Unsafe"],y=[pb,100-pb],marker_color=["#00c864","#ff3232"],text=[f"{pb:.1f}%",f"{100-pb:.1f}%"],textposition="outside"))
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#90e0ef"),height=220,margin=dict(t=10,b=10),yaxis=dict(range=[0,120],showgrid=False),xaxis=dict(showgrid=False),showlegend=False); st.plotly_chart(fig,use_container_width=True)
        with bc:
            st.markdown("##### Pollution Source")
            pp=pollution_model.predict([[pH,turbidity,tds,do]])[0]; ppr=pollution_model.predict_proba([[pH,turbidity,tds,do]])[0]
            st.info(f"🔍 **{pp}**")
            pdf=pd.DataFrame({"Source":pollution_model.classes_,"Prob":[p*100 for p in ppr]}).sort_values("Prob",ascending=True)
            fig=go.Figure(go.Bar(y=pdf["Source"],x=pdf["Prob"],orientation="h",marker_color="#00b4d8",text=[f"{p:.1f}%" for p in pdf["Prob"]],textposition="outside"))
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#90e0ef"),xaxis=dict(range=[0,115],showgrid=True,gridcolor="rgba(255,255,255,0.05)"),yaxis=dict(showgrid=False),height=250,margin=dict(t=10,b=10,l=10),showlegend=False); st.plotly_chart(fig,use_container_width=True)
        st.markdown("---"); st.markdown("##### 📉 DO Trend Forecast")
        tm=train_trend_model(st.session_state.history)
        if tm and st.session_state.history:
            last=st.session_state.history[-1]; ndo=tm.predict([[last["Avg DO"],last["Avg Temp"],last["pH"],last["TDS"]]])[0]
            tc1,tc2,tc3=st.columns(3)
            tc1.metric("Current DO",f"{last['Avg DO']:.2f} mg/L"); tc2.metric("Predicted DO",f"{ndo:.2f} mg/L",delta=f"{ndo-last['Avg DO']:+.2f}",delta_color="normal")
            tc3.metric("Status","⚠️ Below safe" if ndo<river_data["critical_level"] else "✅ Safe")
        else: st.info("ℹ️ 5 readings chahiye.")

    with t4:
        if len(st.session_state.history)>=2:
            hdf=pd.DataFrame(st.session_state.history)
            fig=make_subplots(rows=2,cols=2,subplot_titles=("Avg DO","Avg Temp","pH","Turbidity"),vertical_spacing=0.15)
            for col,color,row,c in [("Avg DO","#00b4d8",1,1),("Avg Temp","#ff8c00",1,2),("pH","#9b72cf",2,1),("Turbidity","#ff6b6b",2,2)]:
                if col in hdf.columns: fig.add_trace(go.Scatter(x=hdf["time"],y=hdf[col],mode="lines+markers",line=dict(color=color,width=2),marker=dict(size=4),showlegend=False),row=row,col=c)
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,12,24,0.5)",font=dict(color="#90e0ef"),height=500,margin=dict(t=40,b=20))
            for an in fig["layout"]["annotations"]: an["font"]=dict(color="#90e0ef",size=12)
            fig.update_xaxes(showgrid=True,gridcolor="rgba(255,255,255,0.04)"); fig.update_yaxes(showgrid=True,gridcolor="rgba(255,255,255,0.04)")
            st.plotly_chart(fig,use_container_width=True)
        else: st.info("Min 2 readings chahiye.")

    with t5:
        try:
            if os.path.exists(ALERT_LOG_FILE):
                with open(ALERT_LOG_FILE) as f: log=json.load(f)
                st.dataframe(pd.DataFrame([{"Alert Key":k,"Last Sent":v,"Cooldown Left (min)":max(0,round(ALERT_COOLDOWN-(datetime.now()-datetime.fromisoformat(v)).total_seconds()/60,1))} for k,v in log.items()]).sort_values("Last Sent",ascending=False),use_container_width=True)
            else: st.info("Koi alert nahi bheja abhi tak.")
        except Exception as e: st.error(str(e))
        if st.button("🔕 Clear Cooldowns"):
            if os.path.exists(ALERT_LOG_FILE): os.remove(ALERT_LOG_FILE)
            st.success("Cleared!")

    with t6:
        def hs(v): return {"Critical":"background-color:rgba(255,50,50,0.2);color:#ff5050","Warning":"background-color:rgba(255,165,0,0.2);color:#ffaa00","Normal":"background-color:rgba(0,200,100,0.2);color:#00c864"}.get(v,"")
        ac=[c for c in ["id","type","battery","DO","temp","pH","turbidity","status","emoji"] if c in df.columns]
        st.dataframe(df[ac].style.applymap(hs,subset=["status"]).format({"DO":"{:.2f}","temp":"{:.1f}","pH":"{:.2f}","turbidity":"{:.1f}","battery":"{:.0f}"}),use_container_width=True,height=320)
        d1,d2=st.columns(2)
        with d1: st.download_button("📥 Sensor Report",df[ac].to_csv(index=False),f"{river}_{city}_{datetime.now().strftime('%Y%m%d_%H%M')}.csv","text/csv")
        with d2:
            if os.path.exists(HISTORY_FILE): st.download_button("📥 Full History",pd.read_csv(HISTORY_FILE).to_csv(index=False),f"history_{datetime.now().strftime('%Y%m%d')}.csv","text/csv")

    with t7:
        all_c=sorted(set(r.get("city","?") for _,r in df.iterrows()))
        sel=st.selectbox("📍 Filter",["All Cities"]+all_c)
        filt=df if sel=="All Cities" else df[df["city"]==sel]
        SC={"Critical":"#ff3232","Warning":"#ffc800","Normal":"#00c864"}
        SB={"Critical":"rgba(255,50,50,0.10)","Warning":"rgba(255,200,0,0.10)","Normal":"rgba(0,200,100,0.08)"}
        def bb(p): c="#00c864" if p>50 else "#ffc800" if p>25 else "#ff3232"; return f"<div style='background:rgba(255,255,255,0.08);border-radius:4px;height:8px;width:100%;margin-top:4px'><div style='background:{c};height:8px;border-radius:4px;width:{min(100,p):.0f}%'></div></div>"
        def db(d,cr): p=min(100,(d/11)*100); c="#ff3232" if d<cr else "#00c864" if d>=7 else "#ffc800"; return f"<div style='background:rgba(255,255,255,0.08);border-radius:4px;height:8px;width:100%;margin-top:4px'><div style='background:{c};height:8px;border-radius:4px;width:{p:.0f}%'></div></div>"
        for rg in [filt.iloc[i:i+3] for i in range(0,len(filt),3)]:
            cols=st.columns(3)
            for col,(_,s) in zip(cols,rg.iterrows()):
                st2=s.get("status","Normal"); sc=SC.get(st2,"#00c864"); sb=SB.get(st2,"rgba(0,200,100,0.08)")
                bat=float(s.get("battery",0)); dv=float(s.get("DO",0))
                up=float(s.get("uptime_h",0)); ups=f"{up*60:.0f} min" if up<1 else f"{up:.1f} h"
                ti={"Fixed":"🏗️","Float":"🌊","Mobile":"📱"}.get(s.get("type",""),"📡")
                with col:
                    st.markdown(f"""<div style="background:{sb};border:1px solid {sc}55;border-top:3px solid {sc};border-radius:14px;padding:16px 18px;margin-bottom:14px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;"><span style="font-size:1.05rem;font-weight:700;color:#e0f4ff;">{ti} {s['id']}</span><span style="background:{sc}22;color:{sc};border:1px solid {sc}66;border-radius:20px;padding:2px 10px;font-size:0.72rem;font-weight:700;">{s.get('emoji','')} {st2}</span></div>
                        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
                            <div style="background:rgba(0,0,0,0.2);border-radius:8px;padding:8px 10px;"><div style="color:rgba(160,200,230,0.6);font-size:0.68rem;text-transform:uppercase;">DO</div><div style="color:#e0f4ff;font-size:1.1rem;font-weight:700;">{dv:.2f} mg/L</div>{db(dv,river_data['critical_level'])}</div>
                            <div style="background:rgba(0,0,0,0.2);border-radius:8px;padding:8px 10px;"><div style="color:rgba(160,200,230,0.6);font-size:0.68rem;text-transform:uppercase;">Temp</div><div style="color:#e0f4ff;font-size:1.1rem;font-weight:700;">{float(s.get('temp',0)):.1f}°C</div></div>
                        </div>
                        <div style="display:flex;justify-content:space-between;font-size:0.72rem;color:rgba(144,224,239,0.5);border-top:1px solid rgba(255,255,255,0.07);padding-top:8px;">
                            <span>📍 {s.get('city','?')}</span><span>⏱ {ups}</span>
                        </div></div>""",unsafe_allow_html=True)

    st.markdown(f"<div style='text-align:center;color:rgba(144,224,239,0.35);font-size:0.75rem;margin-top:20px;'>River Guardian v4.0 • Uttarakhand Jal Sanrakshan • {datetime.now().strftime('%Y')}</div>",unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 2: CAMERA TURBIDITY 📷 — ENHANCED v4.0
# ══════════════════════════════════════════════════════════════════════════════

def page_camera_turbidity():
    st.markdown(SHARED_CSS, unsafe_allow_html=True)

    # ── SESSION STATE INIT ────────────────────────────────────────────────────
    # Auto-set scientific baseline at startup if not already set
    if "cam_baseline" not in st.session_state:
        st.session_state.cam_baseline = SCIENTIFIC_BASELINE.copy()
        st.session_state.cam_baseline_type = "auto"  # "auto" or "manual"
    if "cam_history"     not in st.session_state: st.session_state.cam_history = []
    if "cam_roi"         not in st.session_state: st.session_state.cam_roi = 0.55
    if "cam_wb"          not in st.session_state: st.session_state.cam_wb = True
    if "cam_auto_tg"     not in st.session_state: st.session_state.cam_auto_tg = True  # auto telegram ON
    if "cam_reading_no"  not in st.session_state: st.session_state.cam_reading_no = 0
    if "cam_last_result" not in st.session_state: st.session_state.cam_last_result = None
    if "cam_river_tag"   not in st.session_state: st.session_state.cam_river_tag = "Ganga"

    baseline = st.session_state.cam_baseline
    bl_type  = st.session_state.get("cam_baseline_type","auto")

    # ── SIDEBAR ───────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("### 📷 Turbidity Analyzer v4.0")
        st.markdown("---")

        # River tag (for Telegram messages)
        st.session_state.cam_river_tag = st.selectbox(
            "🏞️ Tag River (for Telegram)",
            list(RIVERS.keys()),
            index=list(RIVERS.keys()).index(st.session_state.cam_river_tag)
        )

        st.markdown("---")
        st.markdown("#### ⚙️ Analysis Settings")
        st.session_state.cam_roi = st.slider("🔍 ROI (center crop)",0.3,0.9,st.session_state.cam_roi,0.05,
                                              help="0.5 = center 50% analyze")
        st.session_state.cam_wb  = st.toggle("💡 White Balance",value=st.session_state.cam_wb,
                                              help="Lighting color cast remove karta hai")

        st.markdown("---")
        st.markdown("#### 📲 Telegram Settings")
        st.session_state.cam_auto_tg = st.toggle(
            "⚡ Auto-send on every photo",
            value=st.session_state.cam_auto_tg,
            help="Har analysis ke baad automatically Telegram pe bhejna"
        )
        if st.session_state.cam_auto_tg:
            st.markdown("<div class='tg-sent'>✅ Auto-Telegram: ON</div>",unsafe_allow_html=True)
        else:
            st.info("ℹ️ Manual mode — button se bhejo")

        st.markdown("---")
        st.markdown("#### 🎯 Baseline")
        bl_src_label = "🔬 Scientific (WHO)" if bl_type=="auto" else "📸 Custom (Your Photo)"
        if bl_type == "auto":
            st.markdown(f"""<div class='baseline-card'>
                <div style='color:#00b4d8;font-size:0.8rem;font-weight:600;margin-bottom:6px;'>{bl_src_label}</div>
                <div class='compare-row'><span>NTU</span><span style='color:#00c864;font-weight:600;'>{baseline.get('ntu','0.8')}</span></div>
                <div style='font-size:0.72rem;color:rgba(144,224,239,0.5);margin-top:6px;'>WHO Standard distilled water value. Apni clean water ki photo le ke override kar sakte ho.</div>
            </div>""",unsafe_allow_html=True)
        else:
            st.markdown(f"""<div class='baseline-card'>
                <div style='color:#ffc800;font-size:0.8rem;font-weight:600;margin-bottom:6px;'>{bl_src_label}</div>
                <div class='compare-row'><span>NTU</span><span style='color:#4dd88a;font-weight:600;'>{baseline.get('ntu','?')}</span></div>
                <div class='compare-row'><span>Set at</span><span style='color:rgba(144,224,239,0.6);'>{baseline.get('set_at','?')}</span></div>
            </div>""",unsafe_allow_html=True)
            if st.button("🔄 Reset to Scientific Baseline"):
                st.session_state.cam_baseline = SCIENTIFIC_BASELINE.copy()
                st.session_state.cam_baseline_type = "auto"
                st.success("✅ Scientific baseline restored!")
                st.rerun()

        st.markdown("---")
        # Session stats
        if st.session_state.cam_history:
            ntus=[h["NTU"] for h in st.session_state.cam_history]
            st.markdown("#### 📊 Session Stats")
            st.metric("📷 Readings", len(ntus))
            st.metric("📈 Avg NTU",  round(sum(ntus)/len(ntus),1))
            st.metric("⬆️ Max NTU",  max(ntus))
            st.metric("⬇️ Min NTU",  min(ntus))

            # Daily summary Telegram button
            st.markdown("---")
            if st.button("📊 Send Daily Summary to Telegram", use_container_width=True):
                grades=[h["Grade"] for h in st.session_state.cam_history]
                from collections import Counter; gc=Counter(grades)
                alert_count=sum(1 for n in ntus if n>=25)
                summary=(
                    f"📊 *Daily Turbidity Summary*\n"
                    f"━━━━━━━━━━━━━━━━━━━\n"
                    f"🌊 River: *{st.session_state.cam_river_tag}*\n"
                    f"📅 Date: {datetime.now().strftime('%Y-%m-%d')}\n\n"
                    f"📷 Total Readings: *{len(ntus)}*\n"
                    f"📈 Avg NTU: *{round(sum(ntus)/len(ntus),1)}*\n"
                    f"⬆️ Max NTU: *{max(ntus)}*\n"
                    f"⬇️ Min NTU: *{min(ntus)}*\n"
                    f"🚨 Alert Readings (≥25 NTU): *{alert_count}*\n\n"
                    f"📋 *Grade Breakdown:*\n"
                    + "\n".join([f"   • {g}: {c} readings" for g,c in gc.items()])
                    + f"\n\n_River Guardian v4.0_"
                )
                ok=send_telegram(summary)
                st.success("✅ Summary bhej diya!") if ok else st.error("❌ Failed")

            if st.button("🗑️ Clear History", use_container_width=True):
                st.session_state.cam_history=[]
                st.session_state.cam_reading_no=0
                st.rerun()

        st.markdown("---")
        st.markdown("""<div class='info-box'><b style='color:#00b4d8;'>📌 Best Results:</b><br>
        🌞 Natural/white light<br>🫙 Transparent glass<br>⬜ White background<br>🎯 Paani frame center mein</div>""",unsafe_allow_html=True)

    # ── MAIN HEADER ───────────────────────────────────────────────────────────
    st.markdown(f"""
    <div style="background:linear-gradient(135deg,rgba(0,180,216,0.13),rgba(0,80,140,0.07));
                border:1px solid rgba(0,180,216,0.3);border-radius:16px;padding:20px 26px;margin-bottom:16px;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
            <div>
                <h1 style="margin:0;font-size:1.8rem!important;">📷 Camera Water Turbidity Analyzer</h1>
                <p style="margin:6px 0 0;color:rgba(180,220,240,0.8);font-size:0.88rem;">
                    Paani ki photo lo → instant NTU | Auto Telegram | Scientific Baseline | v4.0
                </p>
            </div>
            <div style="text-align:right;font-size:0.8rem;color:rgba(144,200,230,0.6);">
                <div>🏞️ {st.session_state.cam_river_tag}</div>
                <div>📊 Readings: {st.session_state.cam_reading_no}</div>
                <div>⚡ Auto-TG: {'ON ✅' if st.session_state.cam_auto_tg else 'OFF'}</div>
            </div>
        </div>
    </div>""",unsafe_allow_html=True)

    # ── BASELINE STATUS BAR ───────────────────────────────────────────────────
    bl_icon = "🔬" if bl_type=="auto" else "📸"
    bl_color = "#00b4d8" if bl_type=="auto" else "#ffc800"
    st.markdown(f"""
    <div style="background:rgba(0,0,0,0.2);border:1px solid {bl_color}44;border-radius:10px;
                padding:10px 16px;margin-bottom:14px;display:flex;align-items:center;gap:12px;">
        <span style="font-size:1.2rem;">{bl_icon}</span>
        <div>
            <span style="color:{bl_color};font-weight:600;font-size:0.85rem;">Baseline Active: {baseline.get('source','Unknown')}</span>
            <span style="color:rgba(144,200,230,0.5);font-size:0.78rem;margin-left:12px;">
                NTU: {baseline.get('ntu','?')} | Grade: {baseline.get('grade','?')}
            </span>
        </div>
        <div style="margin-left:auto;font-size:0.75rem;color:rgba(144,200,230,0.4);">
            Set: {baseline.get('set_at','?')}
        </div>
    </div>""",unsafe_allow_html=True)

    # ── INPUT + RESULT ────────────────────────────────────────────────────────
    col_in, col_out = st.columns([1, 1], gap="large")
    pil_image = None

    with col_in:
        st.markdown("### 📸 Photo Input")
        method = st.radio("", ["📁 Upload Photo", "📷 Webcam"], horizontal=True, label_visibility="collapsed")
        if method == "📁 Upload Photo":
            up = st.file_uploader("Paani ki photo yahan drop karo", type=["jpg","jpeg","png","bmp","webp"])
            if up:
                pil_image = Image.open(up)
                st.image(pil_image, caption="Uploaded", use_column_width=True)
        else:
            ci = st.camera_input("Paani ko frame ke center mein rakho")
            if ci:
                pil_image = Image.open(ci)

        if pil_image:
            st.markdown("---")
            st.markdown("#### 🎯 Override Baseline (Optional)")
            st.caption("Agar aapke paas clean/distilled paani hai toh uski photo le ke yahan set karo. Warna scientific baseline automatically kaam kar rahi hai.")
            if st.button("✅ Set THIS as Clean Water Baseline", use_container_width=True):
                bl_res = analyze_turbidity(pil_image, None, st.session_state.cam_roi, st.session_state.cam_wb)
                bl_res["source"] = "Custom (Your Photo)"
                bl_res["set_at"] = datetime.now().strftime("%H:%M:%S")
                st.session_state.cam_baseline = bl_res
                st.session_state.cam_baseline_type = "manual"
                st.success(f"✅ Custom baseline set! NTU: {bl_res['ntu']}")
                st.rerun()

    with col_out:
        st.markdown("### 📊 Live Result")
        if pil_image is None:
            st.markdown("""
            <div style="background:rgba(0,0,0,0.18);border:1px dashed rgba(0,180,216,0.25);
                        border-radius:14px;padding:60px 24px;text-align:center;
                        color:rgba(144,200,230,0.4);font-size:0.9rem;">
                ⬅️ Photo upload karo ya webcam use karo<br>
                <span style="font-size:1.2rem;display:block;margin-top:10px;color:rgba(144,200,230,0.25);">
                    Auto-Telegram is {'ON ⚡' if st.session_state.cam_auto_tg else 'OFF'}
                </span>
                <span style="font-size:3rem;display:block;margin-top:8px;">💧</span>
            </div>""",unsafe_allow_html=True)
        else:
            with st.spinner("🔬 Analyzing..."):
                res = analyze_turbidity(
                    pil_image,
                    st.session_state.cam_baseline,
                    st.session_state.cam_roi,
                    st.session_state.cam_wb
                )

            # Auto-save to history
            st.session_state.cam_reading_no += 1
            reading_no = st.session_state.cam_reading_no
            st.session_state.cam_history.append({
                "time": res['timestamp'], "Reading": reading_no,
                "NTU": res['ntu'], "Clarity": res['clarity'],
                "Grade": res['grade'], "Confidence": res['confidence'],
            })
            st.session_state.cam_last_result = res

            # Auto Telegram send
            tg_ok, is_alert = False, False
            if st.session_state.cam_auto_tg:
                tg_ok, is_alert = send_auto_telegram(
                    res, st.session_state.cam_baseline,
                    reading_no, st.session_state.cam_river_tag
                )

            # NTU result card
            conf_color = "#00c864" if res["confidence"] >= 70 else "#ffc800"
            bl_adj_note = "<div style='font-size:0.72rem;color:#ffc800;margin-top:4px;'>⚡ Baseline-adjusted result</div>"

            st.markdown(f"""
            <div style="background:rgba(0,0,0,0.22);border:1px solid {res['color']}44;
                        border-top:3px solid {res['color']};border-radius:14px;
                        padding:20px;text-align:center;margin-bottom:10px;">
                <div style="display:flex;justify-content:space-between;margin-bottom:8px;">
                    <span style="font-size:0.72rem;color:rgba(180,220,240,0.45);text-transform:uppercase;letter-spacing:0.1em;">
                        Turbidity (NTU) · Reading #{reading_no}
                    </span>
                    <span style="font-size:0.72rem;color:rgba(144,200,230,0.4);">{res['timestamp']}</span>
                </div>
                <div style="font-family:monospace;font-size:3.8rem;font-weight:700;color:{res['color']};line-height:1.05;">
                    {res['emoji']} {res['ntu']}
                </div>
                <div style="color:{res['color']};font-size:1.05rem;font-weight:600;margin-top:6px;">{res['grade']}</div>
                <div style="display:flex;justify-content:center;gap:20px;margin-top:10px;font-size:0.78rem;color:rgba(180,220,240,0.5);">
                    <span>Clarity: <b style="color:#90e0ef">{res['clarity']}%</b></span>
                    <span>Confidence: <b style="color:{conf_color}">{res['confidence']}%</b></span>
                </div>
                {bl_adj_note}
            </div>""", unsafe_allow_html=True)

            # Smart status banner
            if res['ntu'] < 5:
                status_class, status_icon, status_text = "status-safe", "💎", "EXCELLENT — Crystal Clear Water"
            elif res['ntu'] < 25:
                status_class, status_icon, status_text = "status-safe", "✅", "SAFE — Clean Water"
            elif res['ntu'] < 60:
                status_class, status_icon, status_text = "status-warn", "⚠️", "CAUTION — Slightly Turbid"
            elif res['ntu'] < 150:
                status_class, status_icon, status_text = "status-warn", "🚫", "WARNING — Moderately Turbid"
            else:
                status_class, status_icon, status_text = "status-danger", "🚨", "DANGER — High Turbidity / Polluted"

            st.markdown(f"""
            <div class="{status_class}" style="margin-bottom:10px;">
                <div style="font-size:1rem;font-weight:700;">{status_icon} {status_text}</div>
                <div style="font-size:0.83rem;margin-top:5px;opacity:0.9;">{res['advice']}</div>
            </div>""", unsafe_allow_html=True)

            # Telegram status
            if st.session_state.cam_auto_tg:
                if tg_ok:
                    tg_label = "🚨 ALERT sent to Telegram!" if is_alert else "📲 Report sent to Telegram!"
                    st.markdown(f"<div class='tg-sent'>{tg_label}</div>", unsafe_allow_html=True)
                else:
                    st.markdown("<div class='tg-fail'>❌ Telegram failed — check bot token</div>", unsafe_allow_html=True)

            # Metrics
            m1,m2,m3 = st.columns(3)
            m1.metric("💧 NTU", res['ntu'])
            m2.metric("🔬 Clarity", f"{res['clarity']}%")
            m3.metric("🎯 Confidence", f"{res['confidence']}%")

            # Color swatch
            r,g,b = res['avg_rgb']
            st.markdown(f"""
            <div style="display:flex;align-items:center;gap:10px;margin:8px 0;font-size:0.78rem;color:rgba(180,220,240,0.6);">
                <div style="width:28px;height:28px;border-radius:5px;background:rgb({r},{g},{b});border:1px solid rgba(255,255,255,0.2);flex-shrink:0;"></div>
                WB avg color: <b style="color:#e0f4ff;">rgb({r},{g},{b})</b> | <b style="color:#e0f4ff;">{res['hex_color']}</b>
            </div>""", unsafe_allow_html=True)

    # ── COMPARISON + CHARTS ───────────────────────────────────────────────────
    if pil_image is not None and st.session_state.cam_last_result is not None:
        res = st.session_state.cam_last_result
        st.markdown("---")

        # BASELINE vs CURRENT COMPARISON
        st.markdown("#### 🔍 Baseline vs Current Reading")
        bc1, bc2, bc3 = st.columns(3)
        with bc1:
            st.markdown(f"""
            <div class="baseline-card">
                <div style="color:#00b4d8;font-size:0.78rem;font-weight:600;margin-bottom:8px;">
                    {'🔬 Scientific Baseline' if bl_type=='auto' else '📸 Custom Baseline'}
                </div>
                <div class="compare-row"><span>NTU</span><span style="color:#00c864;font-weight:700;">{baseline.get('ntu','?')}</span></div>
                <div class="compare-row"><span>Grade</span><span style="color:#4dd88a;">{baseline.get('grade','?')}</span></div>
                <div class="compare-row"><span>Source</span><span style="color:rgba(144,200,230,0.6);font-size:0.75rem;">{baseline.get('source','?')}</span></div>
            </div>""",unsafe_allow_html=True)
        with bc2:
            ntu_diff = round(res['ntu'] - baseline.get('ntu',0), 1)
            diff_color = "#00c864" if ntu_diff <= 0 else "#ffc800" if ntu_diff < 20 else "#ff4040"
            arrow = "⬆️" if ntu_diff > 0 else "⬇️" if ntu_diff < 0 else "➡️"
            st.markdown(f"""
            <div class="baseline-card" style="text-align:center;">
                <div style="color:rgba(144,200,230,0.6);font-size:0.78rem;margin-bottom:8px;">NTU Change</div>
                <div style="font-family:monospace;font-size:2.2rem;font-weight:700;color:{diff_color};">{arrow} {abs(ntu_diff)}</div>
                <div style="font-size:0.78rem;color:{diff_color};margin-top:4px;">
                    {'Better than baseline' if ntu_diff<=0 else 'Worse than baseline'}
                </div>
            </div>""",unsafe_allow_html=True)
        with bc3:
            st.markdown(f"""
            <div class="baseline-card">
                <div style="color:#ffc800;font-size:0.78rem;font-weight:600;margin-bottom:8px;">📷 Current Reading</div>
                <div class="compare-row"><span>NTU</span><span style="color:{res['color']};font-weight:700;">{res['ntu']}</span></div>
                <div class="compare-row"><span>Grade</span><span style="color:{res['color']};">{res['grade']}</span></div>
                <div class="compare-row"><span>Clarity</span><span style="color:#90e0ef;">{res['clarity']}%</span></div>
            </div>""",unsafe_allow_html=True)

        st.markdown("---")
        ch1, ch2 = st.columns([1.2, 1], gap="large")

        with ch1:
            st.markdown("#### 🔬 Parameter Scores")
            sub = res['sub_scores']
            fig = go.Figure(go.Bar(
                x=list(sub.keys()), y=list(sub.values()),
                marker_color=["#00c864" if v>65 else "#ffc800" if v>35 else "#ff4040" for v in sub.values()],
                text=[str(v) for v in sub.values()], textposition="outside",
                textfont=dict(color="#90e0ef",size=11)
            ))
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,12,24,0.4)",
                font=dict(color="#90e0ef",size=11),
                yaxis=dict(range=[0,120],showgrid=True,gridcolor="rgba(255,255,255,0.05)",tickfont=dict(color="#90e0ef")),
                xaxis=dict(showgrid=False,tickfont=dict(color="#90e0ef",size=10)),
                height=260,margin=dict(t=20,b=10,l=10,r=10),showlegend=False)
            st.plotly_chart(fig,use_container_width=True)

        with ch2:
            st.markdown("#### 🎯 NTU Gauge")
            fig=go.Figure(go.Indicator(
                mode="gauge+number",value=min(res['ntu'],500),
                number={"font":{"color":res['color'],"size":30},"suffix":" NTU"},
                gauge={"axis":{"range":[0,500],"tickcolor":"#90e0ef","tickfont":{"color":"#90e0ef","size":10}},
                       "bar":{"color":res['color'],"thickness":0.25},"bgcolor":"rgba(0,0,0,0)","bordercolor":"rgba(0,180,216,0.15)",
                       "steps":[{"range":[0,5],"color":"rgba(0,200,100,0.30)"},{"range":[5,25],"color":"rgba(0,200,100,0.18)"},
                                 {"range":[25,60],"color":"rgba(255,200,0,0.22)"},{"range":[60,150],"color":"rgba(255,100,0,0.22)"},
                                 {"range":[150,500],"color":"rgba(255,40,40,0.25)"}],
                       "threshold":{"line":{"color":"white","width":2},"value":res['ntu']}}))
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",font={"color":"#90e0ef"},height=260,margin=dict(t=20,b=10,l=20,r=20))
            st.plotly_chart(fig,use_container_width=True)

        # WHO Reference Table
        st.markdown("#### 📋 NTU Reference (WHO / BIS Standard)")
        ref_df = pd.DataFrame({
            "NTU Range":["0–5","5–25","25–60","60–150","150–400","400+"],
            "Grade":["Crystal Clear","Clean","Slightly Turbid","Moderately Turbid","High Turbidity","Heavily Polluted"],
            "Drinking Water":["✅ Excellent","✅ Safe (filter)","⚠️ Filtration needed","🚫 Not suitable","⛔ Dangerous","☠️ Severely polluted"],
            "WHO Limit":["<1 NTU ideal","<5 NTU OK","Above limit","Far above","Extreme","Extreme"],
            "Status":["✅" if res['ntu']<5 else "","✅" if 5<=res['ntu']<25 else "","⬅️ Current" if 25<=res['ntu']<60 else "","⬅️ Current" if 60<=res['ntu']<150 else "","⬅️ Current" if 150<=res['ntu']<400 else "","⬅️ Current" if res['ntu']>=400 else ""],
        })
        # Mark current row
        if res['ntu'] < 5: ref_df.at[0,"Status"] = "⬅️ YOU ARE HERE"
        elif res['ntu'] < 25: ref_df.at[1,"Status"] = "⬅️ YOU ARE HERE"
        elif res['ntu'] < 60: ref_df.at[2,"Status"] = "⬅️ YOU ARE HERE"
        elif res['ntu'] < 150: ref_df.at[3,"Status"] = "⬅️ YOU ARE HERE"
        elif res['ntu'] < 400: ref_df.at[4,"Status"] = "⬅️ YOU ARE HERE"
        else: ref_df.at[5,"Status"] = "⬅️ YOU ARE HERE"
        st.dataframe(ref_df,use_container_width=True,hide_index=True)

        # Manual Telegram button (for when auto is off)
        st.markdown("---")
        man_col1, man_col2, man_col3 = st.columns(3)
        with man_col1:
            if not st.session_state.cam_auto_tg:
                if st.button("📲 Send to Telegram Now", use_container_width=True):
                    ok, alrt = send_auto_telegram(res, st.session_state.cam_baseline, st.session_state.cam_reading_no, st.session_state.cam_river_tag)
                    st.success("✅ Bhej diya!" + (" 🚨 ALERT!" if alrt else "")) if ok else st.error("❌ Failed")
            else:
                st.markdown("<div class='tg-sent'>⚡ Auto-Telegram is ON<br>Har photo pe auto-send hoga</div>",unsafe_allow_html=True)
        with man_col2:
            if st.button("📤 Resend Last Report", use_container_width=True):
                ok, alrt = send_auto_telegram(res, st.session_state.cam_baseline, st.session_state.cam_reading_no, st.session_state.cam_river_tag)
                st.success("✅ Resent!") if ok else st.error("❌ Failed")
        with man_col3:
            st.download_button("📥 CSV Download",
                f"reading_no,timestamp,ntu,clarity,grade,confidence,scatter,blue_ratio\n"
                f"{st.session_state.cam_reading_no},{res['timestamp']},{res['ntu']},{res['clarity']},"
                f"{res['grade']},{res['confidence']},{res['scatter']},{res['blue_ratio']}\n",
                f"turbidity_{st.session_state.cam_river_tag}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                "text/csv",use_container_width=True)

    # ── HISTORY CHART ─────────────────────────────────────────────────────────
    if len(st.session_state.cam_history) >= 2:
        st.markdown("---")
        st.markdown("#### 📈 Session Reading History")
        hd = st.session_state.cam_history
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=[f"#{h['Reading']} {h['time']}" for h in hd],
            y=[h["NTU"] for h in hd],
            mode="lines+markers",
            line=dict(color="#00b4d8",width=2),
            marker=dict(size=9,
                color=["#00c864" if h["NTU"]<5 else "#4dd88a" if h["NTU"]<25 else
                       "#ffc800" if h["NTU"]<60 else "#ff8c00" if h["NTU"]<150 else "#ff2828"
                       for h in hd],
                line=dict(color="rgba(0,0,0,0.3)",width=1)),
            fill="tozeroy",fillcolor="rgba(0,180,216,0.05)",
            hovertemplate="<b>%{x}</b><br>NTU: %{y}<extra></extra>"
        ))
        # Baseline reference line
        fig.add_hline(y=baseline.get('ntu',0.8),line_dash="dash",line_color="#00b4d8",
                      annotation_text=f"Baseline ({baseline.get('ntu',0.8)} NTU)",
                      annotation_font_color="#00b4d8",annotation_position="right")
        for lv,lc,lb in [(5,"#00c864","Clear"),(25,"#4dd88a","Clean"),(60,"#ffc800","Slightly Turbid"),(150,"#ff8c00","Moderate")]:
            fig.add_hline(y=lv,line_dash="dot",line_color=lc,
                          annotation_text=lb,annotation_font_color=lc,annotation_position="right")
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,12,24,0.4)",font=dict(color="#90e0ef"),
            xaxis=dict(showgrid=False,tickfont=dict(color="#90e0ef",size=9)),
            yaxis=dict(title="NTU",showgrid=True,gridcolor="rgba(255,255,255,0.05)",tickfont=dict(color="#90e0ef")),
            height=300,margin=dict(t=10,b=10,l=10,r=110),showlegend=False)
        st.plotly_chart(fig,use_container_width=True)

        # Stats row
        ntus=[h["NTU"] for h in hd]
        s1,s2,s3,s4=st.columns(4)
        s1.metric("📊 Avg NTU",round(sum(ntus)/len(ntus),1))
        s2.metric("⬆️ Max NTU",max(ntus))
        s3.metric("⬇️ Min NTU",min(ntus))
        s4.metric("🚨 Alerts",sum(1 for n in ntus if n>=25))

        # Full history table
        with st.expander("📋 View Full Reading Table"):
            st.dataframe(pd.DataFrame(hd),use_container_width=True,hide_index=True)

    # Algorithm info
    with st.expander("🔬 Algorithm Details (v2.1 fix)"):
        st.markdown("""
**v1 ka bug:** `(120-contrast)*1.8` — clear glass mein bhi HIGH contrast hota hai (reflections, edges), isliye clean water bhi 150-200 NTU galat dikhata tha ❌

**v2.1 fix:** `scatter = max(0, 75 - std_dev(luminance))`
- Turbid water → hazy/milky → LOW std_dev → HIGH scatter → HIGH NTU ✅
- Clear water → sharp details → HIGH std_dev → LOW scatter → LOW NTU ✅

**Auto Scientific Baseline:** WHO standard distilled water values (NTU ≈ 0.8) as reference. Jo bhi photo aata hai usse iss baseline ke relative measure kiya jaata hai. Custom baseline override bhi kar sakte ho.

**Auto Telegram:** Har analysis ke baad full report automatically jaati hai. Agar NTU ≥ 25 ho toh 🚨 ALERT format mein jaata hai.
        """)

    st.markdown(f"<div style='text-align:center;color:rgba(144,224,239,0.35);font-size:0.75rem;margin-top:20px;'>Camera Turbidity v4.0 • Auto-Baseline + Auto-Telegram • {datetime.now().strftime('%Y')}</div>",unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
#  MULTI-PAGE NAVIGATION
# ══════════════════════════════════════════════════════════════════════════════

st.set_page_config(
    page_title="River Guardian",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded"
)

pg = st.navigation([
    st.Page(page_river_guardian,   title="River Guardian",   icon="🌊", default=True),
    st.Page(page_camera_turbidity, title="Camera Turbidity", icon="📷"),
])
pg.run()
