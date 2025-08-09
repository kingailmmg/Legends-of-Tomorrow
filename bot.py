#!/usr/bin/env python3
"""
Legends of Tomorrow - Telegram game bot
Features:
- Reads BOT_TOKEN from environment or .env
- SQLite persistence (game.db)
- Seeds 20 characters (mythic / supernatural)
- Players can own 'merged_characters' (characters they obtained)
- Merge two owned characters of the same char_id and same level -> produces one with level+1 (up to MAX_MERGE_LEVEL)
- Fight system: challenge another player in private using an owned character id
- Commands:
    /start
    /mychars      - list owned characters (with internal ids)
    /merge ids    - /merge <id1> <id2>  (merge two owned character rows)
    /fight        - /fight <target_user_id> <your_owned_char_row_id>
    /listchars    - list all base characters and stats
    /help
"""

import os
import time
import random
import sqlite3
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN not set in environment or .env")

DB = "game.db"
MAX_MERGE_LEVEL = 9
ATTACK_COOLDOWN = 3 * 60  # 3 minutes

def db_connect():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

conn = db_connect()
cur = conn.cursor()

# Create tables
cur.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS players (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    gold INTEGER DEFAULT 100,
    gems INTEGER DEFAULT 10,
    last_attack_ts INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS characters (
    char_id INTEGER PRIMARY KEY,
    name TEXT,
    base_hp INTEGER,
    base_atk INTEGER,
    base_def INTEGER
);
CREATE TABLE IF NOT EXISTS merged_characters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER,
    char_id INTEGER,
    level INTEGER DEFAULT 1,
    hp INTEGER,
    atk INTEGER,
    defn INTEGER,
    created_ts INTEGER
);
CREATE TABLE IF NOT EXISTS parts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    char_id INTEGER,
    qty INTEGER DEFAULT 0
);
""")
conn.commit()

# Seed 20 characters if not exist
def seed_characters():
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as c FROM characters")
    if cur.fetchone()["c"] > 0:
        return
    seed = [
        "زيوس","بوسيدون","هاديس","أثينا","أرتميس","أبولو","هرمس","أريس","أفروdita","هيفايستوس",
        "بروميثيوس","غايا","بيرسيوس","أخيل","أورفيوس","تنين مشتعل","طائر الفينيق","وحيد القرن المجنح","روح الغابة","ساحر الزمن"
    ]
    for i, name in enumerate(seed, start=1):
        base_hp = random.randint(100, 160)
        base_atk = random.randint(15, 45)
        base_def = random.randint(10, 40)
        cur.execute("INSERT INTO characters(char_id, name, base_hp, base_attack, base_defense) VALUES (?,?,?,?,?)",
                    (i, name, base_hp, base_atk, base_def))
    conn.commit()

seed_characters()

# Helper functions
def ensure_player(user_id, username=None):
    cur = conn.cursor()
    cur.execute("SELECT * FROM players WHERE user_id=?", (user_id,))
    if cur.fetchone() is None:
        cur.execute("INSERT INTO players(user_id,username) VALUES (?,?)", (user_id, username))
        conn.commit()

def get_owned_chars(user_id):
    cur = conn.cursor()
    cur.execute("SELECT mc.id, mc.char_id, c.name, mc.level, mc.hp, mc.atk, mc.defn, mc.created_ts FROM merged_characters mc JOIN characters c ON mc.char_id=c.char_id WHERE mc.owner_id=? ORDER BY mc.created_ts", (user_id,))
    return cur.fetchall()

def can_attack(user_id):
    cur = conn.cursor()
    cur.execute("SELECT last_attack_ts FROM players WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    if row is None: return True
    last = row["last_attack_ts"]
    return (time.time() - last) >= ATTACK_COOLDOWN

def set_attack_ts(user_id):
    cur = conn.cursor()
    cur.execute("UPDATE players SET last_attack_ts=? WHERE user_id=?", (int(time.time()), user_id))
    conn.commit()

def add_merged_char(owner_id, char_id, level=1):
    cur = conn.cursor()
    cur.execute("SELECT base_hp, base_attack, base_defense FROM characters WHERE char_id=?", (char_id,))
    r = cur.fetchone()
    base_hp, base_atk, base_def = r["base_hp"], r["base_attack"], r["base_defense"]
    hp = int(base_hp * (1 + 0.12*(level-1)))
    atk = int(base_atk * (1 + 0.10*(level-1)))
    defn = int(base_def * (1 + 0.08*(level-1)))
    cur.execute("INSERT INTO merged_characters(owner_id,char_id,level,hp,atk,defn,created_ts) VALUES (?,?,?,?,?,?,?)",
                (owner_id, char_id, level, hp, atk, defn, int(time.time())))
    conn.commit()
    return cur.lastrowid

# API commands
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user.id, user.username)
    text = ("🎖️ مرحبًا في Legends of Tomorrow!\n\n"
            "الأوامر الأساسية:\n"
            "/mychars - عرض شخصياتك المملوكة\n"
            "/listchars - عرض كل الشخصيات الأساسية\n"
            "/merge <id1> <id2> - دمج شخصيتين مملوكتين لرفع المستوى\n"
            "/fight <target_user_id> <your_owned_row_id> - تحدي لاعب آخر (في الخاص)\n"
            "/help - تعليمات إضافية\n")
    await update.message.reply_text(text)

async def listchars(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cur = conn.cursor()
    cur.execute("SELECT char_id, name, base_hp, base_attack, base_defense FROM characters ORDER BY char_id")
    rows = cur.fetchall()
    lines = ["📜 قائمة الشخصيات الأساسية:"]
    for r in rows:
        lines.append(f"{r['char_id']}. {r['name']}  HP:{r['base_hp']} ATK:{r['base_attack']} DEF:{r['base_defense']}")
    await update.message.reply_text("\n".join(lines))

async def mychars(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user.id, user.username)
    rows = get_owned_chars(user.id)
    if not rows:
        cur = conn.cursor()
        cur.execute("SELECT char_id FROM characters ORDER BY RANDOM() LIMIT 1")
        c = cur.fetchone()
        new_id = add_merged_char(user.id, c["char_id"], level=1)
        rows = get_owned_chars(user.id)
    lines = ["🎒 شخصياتك المملوكة:"]
    for r in rows:
        lines.append(f"#{r['id']} — [{r['char_id']}] {r['name']} Lv.{r['level']}  HP:{r['hp']} ATK:{r['atk']} DEF:{r['defn']}")
    lines.append("\nاستخدم: /merge <id1> <id2> لدمج اثنين (يجب أن يكونا من نفس char_id ونفس المستوى).")
    await update.message.reply_text("\n".join(lines))

async def merge_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user.id, user.username)
    args = context.args
    if len(args) != 2:
        await update.message.reply_text("استخدام: /merge <owned_row_id1> <owned_row_id2>")
        return
    try:
        id1 = int(args[0]); id2 = int(args[1])
    except:
        await update.message.reply_text("معرّفات خاطئة — يجب أن تكون أرقام.")
        return
    cur = conn.cursor()
    cur.execute("SELECT * FROM merged_characters WHERE id=? AND owner_id=?", (id1, user.id))
    r1 = cur.fetchone()
    cur.execute("SELECT * FROM merged_characters WHERE id=? AND owner_id=?", (id2, user.id))
    r2 = cur.fetchone()
    if not r1 or not r2:
        await update.message.reply_text("واحدة أو كلتا الشخصيتين غير موجودتين في ملكيتك.")
        return
    if r1["char_id"] != r2["char_id"] or r1["level"] != r2["level"]:
        await update.message.reply_text("الدمج يتطلب شخصيتين من نفس النوع ونفس المستوى.")
        return
    if r1["level"] >= MAX_MERGE_LEVEL:
        await update.message.reply_text("هذان في أقصى مستوى ولا يمكن دمجهما لرفع مستوى آخر.")
        return
    new_level = r1["level"] + 1
    char_id = r1["char_id"]
    cur.execute("DELETE FROM merged_characters WHERE id IN (?,?)", (id1, id2))
    conn.commit()
    new_row_id = add_merged_char(user.id, char_id, level=new_level)
    await update.message.reply_text(f"✨ تم الدمج! حصلت على شخصية جديدة (row id #{new_row_id}) نوع {char_id} بمستوى {new_level}.")

async def fight_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user.id, user.username)
    args = context.args
    if len(args) != 2:
        await update.message.reply_text("استخدام: /fight <target_user_id> <your_owned_char_row_id>")
        return
    try:
        target_id = int(args[0]); your_row_id = int(args[1])
    except:
        await update.message.reply_text("المعطيات يجب أن تكون أرقام.")
        return
    if not can_attack(user.id):
        await update.message.reply_text(f"⏳ عليك الانتظار حتى تنتهي مدة الكولداون ({ATTACK_COOLDOWN//60} دقيقة).")
        return
    cur = conn.cursor()
    cur.execute("SELECT mc.*, c.name FROM merged_characters mc JOIN characters c ON mc.char_id=c.char_id WHERE mc.id=? AND mc.owner_id=?", (your_row_id, user.id))
    your = cur.fetchone()
    if not your:
        await update.message.reply_text("الشخصية المملوكة غير موجودة.")
        return
    cur.execute("SELECT mc.*, c.name, p.user_id as owner_id, p.username FROM merged_characters mc JOIN characters c ON mc.char_id=c.char_id JOIN players p ON mc.owner_id=p.user_id WHERE mc.owner_id=?", (target_id,))
    opp_rows = cur.fetchall()
    if not opp_rows:
        await update.message.reply_text("الخصم لا يملك أي شخصية مسجلة.")
        return
    def power_metric(r): return r["atk"] + r["defn"] + int(r["hp"]/5)
    opp = max(opp_rows, key=power_metric)
    your_attack = your["atk"] * (1 + random.uniform(-0.05, 0.05))
    your_def = your["defn"] * (1 + random.uniform(-0.05, 0.05))
    opp_attack = opp["atk"] * (1 + random.uniform(-0.05, 0.05))
    opp_def = opp["defn"] * (1 + random.uniform(-0.05, 0.05))
    dmg_to_opp = max(1, int(your_attack - opp_def))
    dmg_to_you = max(1, int(opp_attack - your_def))
    new_opp_hp = max(0, opp["hp"] - dmg_to_opp)
    new_your_hp = max(0, your["hp"] - dmg_to_you)
    cur.execute("UPDATE merged_characters SET hp=? WHERE id=?", (new_opp_hp, opp["id"]))
    cur.execute("UPDATE merged_characters SET hp=? WHERE id=?", (new_your_hp, your["id"]))
    conn.commit()
    if dmg_to_opp > dmg_to_you:
        cur.execute("UPDATE players SET gold=gold+15, gems=gems+1 WHERE user_id=?", (user.id,))
        conn.commit()
        result = f"✅ فزت! ألحقت {dmg_to_opp} ضرراً بالخصم. ربحت 15 ذهب و1 ماس."
    elif dmg_to_you > dmg_to_opp:
        cur.execute("UPDATE players SET gold=gold+8 WHERE user_id=?", (target_id,))
        conn.commit()
        result = f"❌ خسرت! تلقيت {dmg_to_you} ضرر. الخصم حصل على 8 ذهب."
    else:
        result = "🤝 تعادل! كلا الطرفين أصاب الآخر بأضرار متساوية."
    set_attack_ts(user.id)
    try:
        await context.bot.send_message(chat_id=user.id, text=f"🛡️ قتالك مع {opp['name']}:\n{result}\nحالتك الآن HP:{new_your_hp}\nحالة الخصم HP:{new_opp_hp}")
    except:
        pass
    try:
        await context.bot.send_message(chat_id=opp["owner_id"], text=f"⚔️ تم مهاجمتك بواسطة @{user.username or user.id}.\nحالتك الآن HP:{new_opp_hp}")
    except:
        pass
    await update.message.reply_text("✅ تم تنفيذ القتال. راجع رسائل الخاص لمزيد من التفاصيل.")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = ("مساعدة - أوامر:\n"
           "/mychars - عرض شخصياتك\n"
           "/listchars - عرض الشخصيات الأساسية\n"
           "/merge <id1> <id2> - دمج شخصيتين مملوكتين\n"
           "/fight <target_user_id> <your_owned_row_id> - تحدي لاعب\n")
    await update.message.reply_text(txt)

def ensure_starter_for(user_id):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as c FROM merged_characters WHERE owner_id=?", (user_id,))
    if cur.fetchone()["c"] == 0:
        cur.execute("SELECT char_id FROM characters ORDER BY RANDOM() LIMIT 1")
        ch = cur.fetchone()
        add_merged_char(user_id, ch["char_id"], level=1)

async def pre_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user.id, user.username)
    ensure_starter_for(user.id)
    await start(update, context)

def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", pre_start))
    app.add_handler(CommandHandler("listchars", listchars))
    app.add_handler(CommandHandler("mychars", mychars))
    app.add_handler(CommandHandler("merge", merge_cmd))
    app.add_handler(CommandHandler("fight", fight_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
