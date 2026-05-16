import cloudscraper
import requests
import time
import re
import os
from datetime import datetime, timedelta, timezone
from deep_translator import GoogleTranslator
import threading
import telebot
import feedparser
from google import genai
from bs4 import BeautifulSoup
from flask import Flask

# --- CONFIG ---
TOKEN = os.environ.get("TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

bot = telebot.TeleBot(TOKEN)
client = genai.Client(api_key=GEMINI_API_KEY)
MODEL_NAME = "gemini-2.5-flash" 

app = Flask('')

@app.route('/')
def home():
    return "Bot is running!"

def run_server():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

# --- LOG ---
def log(msg, level="INFO"):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] [{level}] {msg}")

# --- DATA ---
rss_news_store = []
sent_links = set()
MAX_NEWS = 5000
CLEAR_COUNT = 1000

## 🔴 చంటి గారి 100% పక్కా మాస్టర్ వాచ్‌లిస్ట్
MY_WATCHLIST = [
    # 1. A - B Stocks
    "ANANTRAJ", "ANANT RAJ", "APOLLO", "APOLLO HOSPITALS", "BBOX", "BLACK BOX", 
    "BEL", "BHARAT ELECTRONICS", "BHARTIARTL", "BHARTI AIRTEL", "AIRTEL", 
    "BLS", "BLS INTERNATIONAL", "BLUECLOUD", "BLUE CLOUD", "BSE", "BSE LTD",

    # 2. C - G Stocks
    "CDSL", "CGPOWER", "CG POWER", "CHOLAFIN", "CHOLAMANDALAM", "CLEANMAX", "CLEAN MAX",
    "COFORGE", "DIXON", "DIXON TECH", "E2E", "E2E NETWORKS", "EIEL", "Enviro Infra Engineers Ltd", 
    "ETERNAL", "FRACTAL", "GMDCLTD", "GMDC", "GOKEX", "GOKALDAS EXPORTS", 
    "GROWW", "GRSE", "EMMVEE", "EMMVEE SOLAR", "EMMVEE PHOTOVOLTAIC", 

    # 3. H - K Stocks
    "HAL", "HINDUSTAN AERONAUTICS", "HDFCBANK", "HDFC BANK", "HINDCOPPER", "HINDUSTAN COPPER",
    "IDEA", "VODAFONE IDEA", "IDFCFIRSTB", "IDFC FIRST", "INDIGO", "INTERGLOBE AVIATION",
    "INFY", "INFOSYS", "INTERARCH", "ITC", "ITCHOTELS", "ITC HOTELS", "JKTYRE", "JK TYRE",
    "JSWSTEEL", "JSW STEEL", "KALAMANDIR", "SAI SILKS", "KALYANKJIL", "KALYAN JEWELLERS", 
    "KAYNES", "KAYNES TECH", "KEC", "KEC INTERNATIONAL",

    # 4. L - R Stocks
    "LEMONTREE", "LEMON TREE", "LENSKART", "LGEINDIA", "LG ELECTRONICS", "LT", "L&T", 
    "LARSEN", "M&M", "MAHINDRA", "MAZDOCK", "MAZAGON DOCK", "MCX", "MEESHO", 
    "NESTLEIND", "NESTLE", "NESTLE INDIA", "NH", "NARAYANA HRUDAYALAYA", 
    "NTPC", "NYKAA", "FSN E-COMMERCE","OLAELEC", "OLA ELECTRIC", "POLYCAB", "PROTEAN", 
    "RELIANCE", "RIL", "PROTEAN eGOV TECHNOLOGIES", "PROTEAN eGOV", "RELIANCE INDUSTRIES", "RELIANCE JIO", "RELIANCE RETAIL", 

    # 5. S - Z Stocks
    "SAILIFE", "SAI LIFE", "SBIN", "SBI", "STATE BANK", "SEPC", "SHAKTIPUMP", "SHAKTI PUMPS",
    "SHRIRAMFIN", "SHRIRAM FINANCE", "SJS", "SJS ENTERPRISES", "SKIPPER", "SONACOMS", "SONA BLW",
    "SUZLON", "SUZLON ENERGY", "TATASTEEL", "TATA STEEL", "TCS", "TIPSMUSIC", "TIPS MUSIC",
    "TITAN", "TITAN COMPANY", "TVSMOTOR", "TVS MOTOR", "URBANCO", "URBAN COMPANY",
    "WABAG", "VA TECH WABAG", "WAAREEENER", "WAAREE ENERGIES", "YATHARTH", "YATHARTH HOSPITAL", 
    "YATRA", "YATRA ONLINE", "ZAGGLE", "ZAGGLE PREPAID"
]

# 🔴 2. మార్కెట్ దిశను మార్చే అత్యంత కీలకమైన గ్లోబల్ & డొమెస్టిక్ కీవర్డ్స్
MARKET_KEYWORDS = [
    "rbi rate", "repo rate", "rate cut", "rate hike", "fed decision", "fomc", 
    "powell", "shaktikanta", "monetary policy", "వడ్డీ రేటు", "రెపో రేటు",
    "budget 2026", "union budget", "gst rate change", "government policy", "corporate tax",
    "cabinet decision", "import duty", "export ban", "ప్రభుత్వ నిర్ణయం", "బడ్జెట్",
    "gdp growth", "us gdp", "cpi inflation", "india gdp", "ద్రవ్యోల్బణం",
    "war breaks out", "sanctions", "crude spike", "opec decision", "యుద్ధం", "ఆంక్షలు",
    "market crash", "circuit breaker", "scam", "sebi ban", "అత్యవసర"
]

# 🔴 3. రెండింటినీ కలిపి ఒకే మాస్టర్ లిస్ట్‌గా మార్చడం
IMPORTANT_KEYWORDS = MARKET_KEYWORDS + [stock.lower() for stock in MY_WATCHLIST]

def translate(text):
    try:
        return GoogleTranslator(source='auto', target='te').translate(text)
    except:
        return text

def safe_html_text(text):
    if not text: return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def safe_html_url(url):
    if not url: return ""
    return str(url).replace("&", "&amp;").replace('"', '&quot;').replace("'", "&#39;")

def clean_html_tags(text):
    if not text: return ""
    return re.sub('<[^>]+>', '', text).strip()

# --- స్మార్ట్ పక్కా వర్డ్ మ్యాచింగ్ ఫంక్షన్ ---
def check_if_important(text_to_check):
    if not text_to_check: return False
    lowercase_text = text_to_check.lower()
    
    for keyword in IMPORTANT_KEYWORDS:
        if re.search(r'\b' + re.escape(keyword) + r'\b', lowercase_text):
            return True
            
    return False

def send_long_message(chat_id, text, parse_mode='HTML'):
    if len(text) <= 3800:
        try:
            bot.send_message(chat_id, text, parse_mode=parse_mode, disable_web_page_preview=True)
        except Exception as e:
            log(f"⚠️ HTML Parse Error, sending plain text: {e}", "WARNING")
            clean_text = clean_html_tags(text)
            bot.send_message(chat_id, clean_text)
        return

    log("⚠️ Message too long, splitting...", "WARNING")
    lines = text.split('\n\n')
    current_chunk = ""
    for line in lines:
        if len(current_chunk) + len(line) + 2 > 3800:
            try:
                bot.send_message(chat_id, current_chunk, parse_mode=parse_mode, disable_web_page_preview=True)
            except:
                bot.send_message(chat_id, clean_html_tags(current_chunk))
            current_chunk = line + '\n\n'
        else:
            current_chunk += line + '\n\n'
    
    if current_chunk:
        try:
            bot.send_message(chat_id, current_chunk, parse_mode=parse_mode, disable_web_page_preview=True)
        except:
            bot.send_message(chat_id, clean_html_tags(current_chunk))

def manage_memory():
    global rss_news_store
    if len(rss_news_store) > MAX_NEWS:
        rss_news_store = rss_news_store[CLEAR_COUNT:]
        log(f"✅ Memory cleaned.")

# =========================
# 🟢 NORMAL RSS
# =========================
RSS_FEEDS = {
    "CNBC": "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/latest.xml",
    "Economic Times": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
}

def fetch_normal_rss():
    log("🌍 NORMAL RSS STARTED...")
    while True:
        for name, url in RSS_FEEDS.items():
            try:
                res = requests.get(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                        "Accept": "application/rss+xml, application/xml;q=0.9,*/*;q=0.8"
                    },
                    timeout=15
                )

                feed = feedparser.parse(res.content)

                if not feed.entries:
                    log(f"⚠️ No entries from {name}")
                    continue

                for entry in feed.entries[:10]:
                    link = entry.get("link", "").strip()
                    if not link or link in sent_links:
                        continue

                    sent_links.add(link)

                    title = clean_html_tags(entry.get("title", ""))
                    summary_raw = entry.get("summary") or entry.get("description") or ""
                    clean_desc = clean_html_tags(summary_raw).replace("\n", " ")

                    tel_title = translate(title)
                    tel_desc = translate(clean_desc[:800])

                    is_important = check_if_important(title) or check_if_important(tel_title)

                    g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={link}"

                    s_name = safe_html_text(name)
                    s_title = safe_html_text(title)
                    s_tel_title = safe_html_text(tel_title)
                    s_tel_desc = safe_html_text(tel_desc)
                    s_link = safe_html_url(link)
                    s_g_trans = safe_html_url(g_trans_url)

                    header = "🚨🚨 <b>IMPORTANT MARKET ALERT</b> 🚨🚨\n\n" if is_important else "📌 "

                    msg = (
                        f'{header}<b>{s_tel_title}</b>\n\n'
                        f'🇬🇧 <b>English Title:</b>\n{s_title}\n\n'
                        f'🇮🇳 <b>తెలుగు సమ్మరీ:</b>\n{s_tel_desc}\n\n'
                        f'🌐 <b>{s_name}</b>\n'
                        f'🔗 <a href="{s_g_trans}">Read More in Telugu</a> | <a href="{s_link}">English Original</a>'
                    )
                    
                    ist_now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)

                    news_entry = {
                        "time": ist_now,
                        "type": "NORMAL",
                        "source": name,
                        "title": tel_title,
                        "desc": tel_desc,
                        "link": link,
                        "full_text": title + " " + clean_desc
                    }
                    rss_news_store.append(news_entry)
                    manage_memory()

                    try:
                        sent_msg = bot.send_message(CHAT_ID, msg, parse_mode='HTML', disable_web_page_preview=False)
                        
                        if is_important:
                            bot.pin_chat_message(CHAT_ID, sent_msg.message_id, disable_notification=False)
                            log(f"📌 Normal RSS Important News Pinned: {title}")
                            
                    except Exception as e:
                        log(f"❌ Telegram send/pin error: {e}", "ERROR")

                    time.sleep(1)

            except Exception as e:
                log(f"❌ RSS Error {name}: {e}", "ERROR")

        time.sleep(120)

# =========================
# 🔵 X RSS
# =========================
X_RSS_FEEDS = {
    "NDTV Profit (X)": "https://nitter.net/NDTVProfitIndia/rss",
    "ET NOW (X)": "https://nitter.net/ETNOWlive/rss",
    "Redbox X": "https://nitter.net/REDBOXINDIA/rss"
}

def get_image_url(entry):
    try:
        if hasattr(entry, 'media_content') and entry.media_content:
            return entry.media_content[0]['url']
        soup = BeautifulSoup(str(entry.get('summary', '')), 'html.parser')
        img = soup.find('img')
        return img['src'] if img and img.get('src') else None
    except: return None

def clean_x_text(text):
    junk = [r'http\S+', r'www\.\S+', r'@\w+', r'#\w+', r'⤵️', r'\|']
    for p in junk:
        text = re.sub(p, '', text, flags=re.IGNORECASE)
    return clean_html_tags(re.sub(r'\s+', ' ', text).strip())

def fetch_x_rss():
    log("🐦 X RSS STARTED...")
    scraper = cloudscraper.create_scraper()
    while True:
        for name, url in X_RSS_FEEDS.items():
            try:
                res = scraper.get(url, timeout=20)
                if res.status_code != 200: continue
                feed = feedparser.parse(res.content)

                for entry in feed.entries[:5]:
                    link = entry.get("link", "").strip()
                    if not link or link in sent_links: continue
                    sent_links.add(link)

                    title = clean_x_text(entry.get("title", ""))
                    tel_title = translate(title)
                    
                    is_important = check_if_important(title) or check_if_important(tel_title)
                    
                    g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={link}"

                    s_name = safe_html_text(name)
                    s_title = safe_html_text(title)
                    s_tel_title = safe_html_text(tel_title)
                    s_link = safe_html_url(link)
                    s_g_trans = safe_html_url(g_trans_url)

                    header = "🚀 <b>IMPORTANT X UPDATE</b> 🚨\n\n" if is_important else f"🚀 <b>{s_name} Update</b>\n\n"

                    msg = (
                        f"{header}"
                        f"📌 <b>{s_tel_title}</b>\n\n"
                        f"🇬🇧 {s_title}\n\n"
                        f'🔗 <a href="{s_g_trans}">Read More in Telugu</a> | <a href="{s_link}">English Original</a>'
                    )
                    ist_now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)

                    news_entry = {
                        "time": ist_now,
                        "type": "X",
                        "source": name,
                        "title": tel_title,
                        "link": link
                    }
                    rss_news_store.append(news_entry)
                    manage_memory()

                    image_url = get_image_url(entry)
                    try:
                        if image_url:
                            sent_msg = bot.send_photo(CHAT_ID, image_url, caption=msg[:1024], parse_mode='HTML')
                        else:
                            sent_msg = bot.send_message(CHAT_ID, msg, parse_mode='HTML', disable_web_page_preview=False)
                        
                        if is_important:
                            bot.pin_chat_message(CHAT_ID, sent_msg.message_id, disable_notification=False)
                            log(f"📌 X RSS Important News Pinned: {title}")
                            
                    except Exception as e:
                        log(f"❌ X Telegram Send/Pin Error: {e}", "ERROR")

                    time.sleep(2)

            except Exception as e:
                log(f"❌ X RSS Error {name}: {e}", "ERROR")
        time.sleep(120)

# =========================
# 🤖 AI SUMMARY
# =========================
@bot.message_handler(commands=['summary'])
def summary(message):
    if not rss_news_store:
        bot.reply_to(message, "❌ లిస్ట్‌లో వార్తలు ఏమీ లేవు")
        return

    bot.send_message(CHAT_ID, "🔍 AI విశ్లేషణ జరుగుతోంది (Normal RSS మాత్రమే)...")
    
    normal_news = [n['full_text'] for n in rss_news_store if isinstance(n, dict) and n.get('type') == "NORMAL"]
    
    if not normal_news:
        bot.reply_to(message, "⚠️ విశ్లేషించడానికి Normal RSS వార్తలు ఏమీ లేవు.")
        return

    rss_data = "\n".join(normal_news[-100:])
    prompt = f"Analyze these news items in 4 sections: Corporate, National, Global, and Outlook. Output in Telugu (Do not use Markdown stars or html tags):\n{rss_data}"

    try:
        response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        final_text = safe_html_text(response.text)
        send_long_message(CHAT_ID, f"📊 <b>AI విశ్లేషణ (Normal RSS)</b>\n\n{final_text}", parse_mode='HTML')
        log("✅ Summary sent")
    except Exception as e:
        log(f"❌ AI Error: {e}", "ERROR")
        
# =========================
# 📋 LIST SPECIAL 
# =========================
@bot.message_handler(commands=['list'])
def list_news(message):
    only_normal = [n for n in rss_news_store if isinstance(n, dict) and n.get('type') == "NORMAL"]

    if not only_normal:
        bot.reply_to(message, "❌ ప్రస్తుతం ఏ Normal RSS వార్తలు లేవు.")
        return

    args = message.text.split()
    try:
        page = int(args[1]) if len(args) > 1 else 1
    except:
        page = 1

    per_page = 25
    total_news = len(only_normal)
    total_pages = (total_news + per_page - 1) // per_page

    reversed_store = list(reversed(only_normal))
    start = (page - 1) * per_page
    page_news = reversed_store[start:start + per_page]

    response = f"📋 <b>ఇటీవలి వార్తలు (Normal RSS) - పేజీ {page}/{total_pages}</b>\n"
    response += f"📊 <b>మొత్తం వార్తలు:</b> {total_news}\n\n"

    for i, news in enumerate(page_news, start + 1):
        s_title = safe_html_text(news['title'])
        s_url = safe_html_url(news['link'])
        # టైమ్‌లైన్ లిస్ట్‌లో కూడా గూగుల్ ట్రాన్స్‌లేట్ లింక్ యాడ్ చేయబడింది
        g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={news['link']}"
        s_g_trans = safe_html_url(g_trans_url)
        response += f'{i}. {s_title} <a href="{s_g_trans}">[తెలుగు]</a> | <a href="{s_url}">[Original]</a>\n\n'

    response += f"📌 తదుపరి పేజీ: /list {page + 1}\n"
    send_long_message(CHAT_ID, response, parse_mode='HTML')

# =========================
# 📋 NORMAL RSS TIME BASED GET (Smart Time)
# =========================
@bot.message_handler(commands=['get'])
def get_normal_rss_by_time(message):
    args = message.text.split()
    if len(args) < 2:
        bot.reply_to(message, "❌ సమయం చెప్పండి. ఉదా: `/get 11`")
        return

    try:
        hour = int(args[1])
        if not (0 <= hour <= 23):
            bot.reply_to(message, "❌ సమయం 0 నుండి 23 మధ్యలో ఉండాలి.")
            return

        now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)
        target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        
        if hour > now.hour:
            target_time = target_time - timedelta(days=1)

        filtered_news = [
            n for n in rss_news_store 
            if isinstance(n, dict) and n.get('type') == "NORMAL" and n.get('time') >= target_time
        ]

        if not filtered_news:
            bot.reply_to(message, f"⚠️ {target_time.strftime('%d-%m %H:%M')} తర్వాత ఎటువంటి Normal RSS వార్తలు లేవు.")
            return

        time_str = safe_html_text(target_time.strftime('%d %b, %H:%M'))
        report = f"🕒 <b>Normal RSS వార్తలు ({time_str}) నుండి:</b>\n"
        report += f"📊 <b>మొత్తం వార్తలు:</b> {len(filtered_news)}\n\n"
        
        for i, n in enumerate(filtered_news, 1):
            t = safe_html_text(n['time'].strftime('%H:%M'))
            s_title = safe_html_text(n['title'])
            s_source = safe_html_text(n['source'])
            s_url = safe_html_url(n['link'])
            # 🔴 ఇక్కడ స్మార్ట్ తెలుగు లింక్ యాడ్ చేశాను చంటి గారు
            g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={n['link']}"
            s_g_trans = safe_html_url(g_trans_url)
            report += f'{i}. [{t}] <b>{s_title}</b>\n🌐 {s_source} | <a href="{s_g_trans}">తెలుగులో చదవండి</a> | <a href="{s_url}">Original</a>\n\n'

        send_long_message(CHAT_ID, report, parse_mode='HTML')

    except Exception as e:
        log(f"Error in get_normal: {e}", "ERROR")
        bot.reply_to(message, "❌ సమయం సరిగ్గా ఇవ్వండి.")
        
# =========================
# 📋 REDBOX TIME BASED GET (Smart Time)
# =========================
@bot.message_handler(commands=['getred'])
def get_redbox_by_time(message):
    args = message.text.split()
    if len(args) < 2: return

    try:
        hour = int(args[1])
        now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)
        target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if hour > now.hour: target_time = target_time - timedelta(days=1)

        filtered_news = [
            n for n in rss_news_store 
            if isinstance(n, dict) and n.get('source') == "Redbox X" and n.get('time') >= target_time
        ]

        if not filtered_news: return

        time_str = safe_html_text(target_time.strftime('%d %b, %H:%M'))
        report = f"🚩 <b>Redbox వార్తలు ({time_str}) నుండి:</b>\n"
        report += f"📊 <b>మొత్తం:</b> {len(filtered_news)}\n\n"
        
        for i, n in enumerate(filtered_news, 1):
            t = safe_html_text(n['time'].strftime('%H:%M'))
            s_title = safe_html_text(n['title'])
            s_url = safe_html_url(n['link'])
            # 🔴 రెడ్‌బాక్స్ కోసం కూడా గూగుల్ తెలుగు ట్రాన్స్‌లేట్ లింక్
            g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={n['link']}"
            s_g_trans = safe_html_url(g_trans_url)
            report += f'{i}. [{t}] <b>{s_title}</b>\n🔗 <a href="{s_g_trans}">తెలుగులో చదవండి</a> | <a href="{s_url}">Original</a>\n\n'

        send_long_message(message.chat.id, report, parse_mode='HTML')
    except Exception as e:
        log(f"Error in getred: {e}", "ERROR")

# =========================
# 🐦 X RSS TIME BASED GET (Smart Time)
# =========================
@bot.message_handler(commands=['getx'])
def get_xrss_by_time(message):
    args = message.text.split()
    if len(args) < 2: return

    try:
        hour = int(args[1])
        now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)
        target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if hour > now.hour: target_time = target_time - timedelta(days=1)

        filtered_news = [
            n for n in rss_news_store 
            if isinstance(n, dict) and n.get('type') == "X" and n.get('source') != "Redbox X" and n.get('time') >= target_time
        ]

        if not filtered_news: return

        time_str = safe_html_text(target_time.strftime('%d %b, %H:%M'))
        report = f"🐦 <b>X RSS వార్తలు ({time_str}) నుండి:</b>\n"
        report += f"📊 <b>మొత్తం:</b> {len(filtered_news)}\n\n"
        
        for i, n in enumerate(filtered_news, 1):
            t = safe_html_text(n['time'].strftime('%H:%M'))
            s_title = safe_html_text(n['title'])
            s_source = safe_html_text(n['source'])
            s_url = safe_html_url(n['link'])
            # 🔴 ట్విట్టర్/ఎక్స్ ఫీడ్స్ కమాండ్ కోసం తెలుగు లింక్ యాడ్ చేయబడింది
            g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={n['link']}"
            s_g_trans = safe_html_url(g_trans_url)
            report += f'{i}. [{t}] <b>{s_title}</b>\n🌐 {s_source} | <a href="{s_g_trans}">తెలుగులో చదవండి</a> | <a href="{s_url}">Original</a>\n\n'

        send_long_message(message.chat.id, report, parse_mode='HTML')
    except Exception as e:
        log(f"Error in getx: {e}", "ERROR")
        
# =========================
# 📊 SMART AI SUMMARY (Time Based)
# =========================
@bot.message_handler(commands=['summarytime'])
def smart_summary(message):
    args = message.text.split()
    hour = 6
    try:
        if len(args) > 1: hour = int(args[1])
    except: pass

    now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)
    target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if hour > now.hour: target_time = target_time - timedelta(days=1)

    if not rss_news_store: return

    filtered_news = [
        f"Source: {n['source']} | Title: {n['full_text'] if 'full_text' in n else n['title']}" 
        for n in rss_news_store 
        if isinstance(n, dict) and n.get('time') >= target_time
    ]

    if not filtered_news: return

    bot.send_message(message.chat.id, f"🔍 {hour}:00 నుండి వచ్చిన ముఖ్యమైన వార్తలను AI విశ్లేషిస్తోంది...")

    rss_data = "\n".join(filtered_news[-150:])
    prompt = f"Analyze the following financial news. Extract important market news into Corporate, Economy, Global. Summary in Telugu (No html, no stars):\n{rss_data}"

    try:
        response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        final_text = safe_html_text(response.text)
        
        report_header = f"📊 <b>Smart AI Analysis</b>\n"
        report_header += f"⏰ సమయం: {target_time.strftime('%d %b, %H:%M')} నుండి\n"
        report_header += "--------------------------------------\n\n"

        send_long_message(message.chat.id, report_header + final_text, parse_mode='HTML')
    except Exception as e:
        log(f"❌ AI Error: {e}", "ERROR")

if __name__ == "__main__":
    threading.Thread(target=run_server).start()
    threading.Thread(target=fetch_normal_rss, daemon=True).start()
    threading.Thread(target=fetch_x_rss, daemon=True).start()
    log("🚀 BOT STARTED WITH SAFE HTML & AUTO-PIN")
    
    while True:
        try:
            log("📡 Telegram Polling Started...")
            bot.infinity_polling(timeout=60, long_polling_timeout=60)
        except Exception as e:
            log(f"⚠️ Telegram Network Connection Lost: {e}", "WARNING")
            log("🔄 10 సెకన్లలో మళ్లీ రీ-కనెక్ట్ అవ్వడానికి ప్రయత్నిస్తోంది...", "INFO")
            time.sleep(10)