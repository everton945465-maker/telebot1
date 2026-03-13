#!/usr/bin/env python3
"""
TeleBot Pro — Arquivo único
Instalar: pip install flask python-telegram-bot apscheduler
Rodar:    python telebot.py            ← abre a interface no navegador
          python telebot.py --service  ← roda em segundo plano (sem janela)
          python telebot.py --install  ← instala como serviço do sistema (auto-start)
          python telebot.py --uninstall← remove o serviço do sistema
          python telebot.py --status   ← mostra status do serviço
"""

import os, json, asyncio, threading, time, uuid, sys, logging, webbrowser, platform, subprocess
from pathlib import Path
from flask import Flask, request, jsonify, Response, send_from_directory

# ── Dependências opcionais ────────────────────────────────────────
try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    from telegram import Bot
    from telegram.error import TelegramError
except ImportError:
    print("Instalando dependências...")
    os.system(f"{sys.executable} -m pip install flask python-telegram-bot apscheduler -q")
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    from telegram import Bot
    from telegram.error import TelegramError

logging.getLogger("apscheduler").setLevel(logging.ERROR)
logging.getLogger("telegram").setLevel(logging.ERROR)
logging.getLogger("werkzeug").setLevel(logging.ERROR)

BASE_DIR   = Path(__file__).parent
CONFIG     = BASE_DIR / "telebot_config.json"
UPLOAD_DIR = BASE_DIR / "telebot_uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

scheduler = BackgroundScheduler()
scheduler.start()

# ─────────────────────────────────────────────────────────────────
# Config
# ─────────────────────────────────────────────────────────────────
def load():
    if CONFIG.exists():
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    return {"token": "", "groups": [], "messages": [], "schedules": []}

def save(cfg):
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

# ─────────────────────────────────────────────────────────────────
# Scheduler
# ─────────────────────────────────────────────────────────────────
def rebuild():
    for j in scheduler.get_jobs(): j.remove()
    for s in load()["schedules"]:
        if not s.get("active", True): continue
        try:
            days = ",".join(s["days"]) if s.get("days") else "*"
            scheduler.add_job(fire, CronTrigger(hour=s["hour"], minute=s["minute"], day_of_week=days),
                              args=[s["id"]], id=f"s_{s['id']}", replace_existing=True)
        except Exception as e:
            print(f"Erro ao agendar: {e}")

def fire(sid):
    cfg = load()
    s   = next((x for x in cfg["schedules"] if x["id"] == sid), None)
    if not s or not s.get("active", True): return
    msg = next((m for m in cfg["messages"]  if m["id"] == s["message_id"]), None)
    if not msg: return
    gids = s.get("group_ids") or [g["id"] for g in cfg["groups"]]
    for gid in gids:
        threading.Thread(target=_send_sync, args=(cfg["token"], gid, msg), daemon=True).start()

rebuild()

# ─────────────────────────────────────────────────────────────────
# Telegram
# ─────────────────────────────────────────────────────────────────
def _send_sync(token, chat_id, message):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:    loop.run_until_complete(_send(token, chat_id, message))
    finally: loop.close()

async def _send(token, chat_id, message):
    bot   = Bot(token=token)
    mtype = message.get("type", "text")
    cap   = message.get("caption") or None
    try:
        if mtype == "text":
            await bot.send_message(chat_id=chat_id, text=message["text"])
        elif mtype == "photo":
            with open(UPLOAD_DIR / message["file"], "rb") as f:
                await bot.send_photo(chat_id=chat_id, photo=f, caption=cap)
        elif mtype == "audio":
            with open(UPLOAD_DIR / message["file"], "rb") as f:
                await bot.send_audio(chat_id=chat_id, audio=f, caption=cap)
        print(f"✅ Enviado → {chat_id}")
    except TelegramError as e:
        print(f"❌ Erro {chat_id}: {e}")

# ─────────────────────────────────────────────────────────────────
# HTML embutido (interface completa)
# ─────────────────────────────────────────────────────────────────
HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>TeleBot Pro — Painel de Controle</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Syne:wght@400;600;800&display=swap" rel="stylesheet">
<style>
  :root {
    --bg: #0a0c10;
    --surface: #111318;
    --surface2: #181c24;
    --border: #1e2530;
    --accent: #00e5ff;
    --accent2: #7c3aed;
    --success: #00ff88;
    --danger: #ff3b5c;
    --warn: #ffb800;
    --text: #e8edf5;
    --muted: #5a6478;
    --font-mono: 'Space Mono', monospace;
    --font-sans: 'Syne', sans-serif;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: var(--font-sans);
    min-height: 100vh;
    overflow-x: hidden;
  }
  body::before {
    content: '';
    position: fixed; inset: 0;
    background-image:
      linear-gradient(rgba(0,229,255,.03) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,229,255,.03) 1px, transparent 1px);
    background-size: 40px 40px;
    pointer-events: none; z-index: 0;
  }
  .container { max-width: 1100px; margin: 0 auto; padding: 0 24px 80px; position: relative; z-index: 1; }

  /* HEADER */
  header { display: flex; align-items: center; gap: 16px; padding: 32px 0 40px; border-bottom: 1px solid var(--border); margin-bottom: 40px; }
  .logo { width: 48px; height: 48px; background: linear-gradient(135deg, var(--accent), var(--accent2)); border-radius: 14px; display: flex; align-items: center; justify-content: center; font-size: 24px; box-shadow: 0 0 30px rgba(0,229,255,.3); flex-shrink: 0; }
  header h1 { font-size: 28px; font-weight: 800; letter-spacing: -1px; }
  header h1 span { color: var(--accent); }
  .status-dot { margin-left: auto; display: flex; align-items: center; gap: 8px; font-family: var(--font-mono); font-size: 12px; color: var(--muted); }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--muted); }
  .dot.online { background: var(--success); box-shadow: 0 0 8px var(--success); animation: pulse 2s infinite; }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.5} }

  /* TABS */
  .tabs { display: flex; gap: 4px; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 4px; margin-bottom: 32px; }
  .tab { flex: 1; padding: 10px 16px; background: none; border: none; color: var(--muted); font-family: var(--font-sans); font-size: 14px; font-weight: 600; cursor: pointer; border-radius: 9px; transition: all .2s; display: flex; align-items: center; justify-content: center; gap: 8px; }
  .tab:hover { color: var(--text); background: var(--surface2); }
  .tab.active { background: linear-gradient(135deg, rgba(0,229,255,.15), rgba(124,58,237,.15)); color: var(--accent); box-shadow: inset 0 0 0 1px rgba(0,229,255,.3); }

  /* PANELS */
  .panel { display: none; animation: fadeIn .3s ease; }
  .panel.active { display: block; }
  @keyframes fadeIn { from{opacity:0;transform:translateY(8px)} to{opacity:1;transform:none} }

  /* CARD */
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 28px; margin-bottom: 20px; }
  .card-title { font-size: 13px; font-weight: 600; letter-spacing: 1.5px; text-transform: uppercase; color: var(--muted); margin-bottom: 20px; display: flex; align-items: center; gap: 8px; }
  .card-title::before { content: ''; display: block; width: 3px; height: 14px; background: var(--accent); border-radius: 2px; }

  /* FORM */
  .form-group { margin-bottom: 18px; }
  label { display: block; font-size: 12px; font-weight: 600; letter-spacing: .8px; text-transform: uppercase; color: var(--muted); margin-bottom: 8px; }
  input, textarea, select { width: 100%; background: var(--surface2); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; color: var(--text); font-family: var(--font-mono); font-size: 13px; outline: none; transition: border-color .2s, box-shadow .2s; appearance: none; }
  input:focus, textarea:focus, select:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(0,229,255,.1); }
  textarea { resize: vertical; min-height: 90px; }
  select option { background: var(--surface2); }

  /* BUTTONS */
  .btn { display: inline-flex; align-items: center; gap: 8px; padding: 11px 22px; border: none; border-radius: 10px; font-family: var(--font-sans); font-size: 14px; font-weight: 700; cursor: pointer; transition: all .2s; text-decoration: none; }
  .btn-primary { background: linear-gradient(135deg, var(--accent), #00b4cc); color: #000; box-shadow: 0 4px 20px rgba(0,229,255,.25); }
  .btn-primary:hover { transform: translateY(-1px); box-shadow: 0 6px 28px rgba(0,229,255,.4); }
  .btn-primary:active { transform: none; }
  .btn-ghost { background: var(--surface2); color: var(--text); border: 1px solid var(--border); }
  .btn-ghost:hover { border-color: var(--accent); color: var(--accent); }
  .btn-danger { background: rgba(255,59,92,.15); color: var(--danger); border: 1px solid rgba(255,59,92,.3); }
  .btn-danger:hover { background: rgba(255,59,92,.25); }
  .btn-success { background: rgba(0,255,136,.15); color: var(--success); border: 1px solid rgba(0,255,136,.3); }
  .btn-success:hover { background: rgba(0,255,136,.25); }
  .btn-sm { padding: 7px 14px; font-size: 12px; }

  /* FILE UPLOAD */
  .file-drop { border: 2px dashed var(--border); border-radius: 12px; padding: 32px; text-align: center; cursor: pointer; transition: all .2s; position: relative; }
  .file-drop:hover, .file-drop.drag { border-color: var(--accent); background: rgba(0,229,255,.04); }
  .file-drop input[type=file] { position: absolute; inset: 0; opacity: 0; cursor: pointer; width: 100%; height: 100%; }
  .file-drop-icon { font-size: 32px; margin-bottom: 8px; }
  .file-drop-text { font-size: 13px; color: var(--muted); }
  .file-drop-text span { color: var(--accent); }

  /* LIST ITEMS */
  .item-list { display: flex; flex-direction: column; gap: 10px; }
  .list-item { background: var(--surface2); border: 1px solid var(--border); border-radius: 12px; padding: 14px 18px; display: flex; align-items: center; gap: 14px; transition: border-color .2s; }
  .list-item:hover { border-color: rgba(0,229,255,.3); }
  .item-icon { width: 38px; height: 38px; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 18px; flex-shrink: 0; }
  .item-icon.text    { background: rgba(0,229,255,.12); }
  .item-icon.photo   { background: rgba(124,58,237,.15); }
  .item-icon.audio   { background: rgba(255,184,0,.12); }
  .item-icon.group   { background: rgba(0,255,136,.1); }
  .item-icon.schedule{ background: rgba(0,229,255,.1); }
  .item-info  { flex: 1; min-width: 0; }
  .item-name  { font-size: 15px; font-weight: 600; }
  .item-meta  { font-size: 12px; color: var(--muted); font-family: var(--font-mono); margin-top: 2px; }
  .item-actions { display: flex; gap: 8px; align-items: center; flex-shrink: 0; }

  /* TYPE SELECTOR */
  .type-selector { display: flex; gap: 8px; margin-bottom: 20px; }
  .type-btn { flex: 1; padding: 10px; background: var(--surface2); border: 1px solid var(--border); border-radius: 10px; color: var(--muted); font-family: var(--font-sans); font-size: 13px; font-weight: 600; cursor: pointer; transition: all .2s; text-align: center; }
  .type-btn.active { background: rgba(0,229,255,.1); border-color: var(--accent); color: var(--accent); }

  /* TOGGLE */
  .toggle { position: relative; width: 44px; height: 24px; background: var(--border); border-radius: 12px; cursor: pointer; transition: background .2s; flex-shrink: 0; }
  .toggle.on { background: var(--success); }
  .toggle::after { content: ''; position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; background: #fff; border-radius: 50%; transition: transform .2s; }
  .toggle.on::after { transform: translateX(20px); }

  /* DAYS */
  .days-grid { display: flex; gap: 6px; flex-wrap: wrap; }
  .day-btn { width: 40px; height: 40px; background: var(--surface2); border: 1px solid var(--border); border-radius: 10px; color: var(--muted); font-family: var(--font-mono); font-size: 11px; cursor: pointer; transition: all .2s; display: flex; align-items: center; justify-content: center; font-weight: 700; }
  .day-btn.active { background: rgba(0,229,255,.15); border-color: var(--accent); color: var(--accent); }

  /* TIME */
  .time-inputs { display: flex; gap: 10px; align-items: center; }
  .time-sep { font-size: 24px; font-weight: 700; color: var(--accent); }
  .time-inputs input { text-align: center; font-size: 22px; width: 80px; }

  /* TOAST */
  #toast-container { position: fixed; bottom: 24px; right: 24px; z-index: 9999; display: flex; flex-direction: column; gap: 8px; pointer-events: none; }
  .toast { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 18px; font-size: 14px; display: flex; align-items: center; gap: 10px; min-width: 260px; box-shadow: 0 8px 32px rgba(0,0,0,.6); animation: slideIn .3s ease; pointer-events: auto; }
  @keyframes slideIn { from{opacity:0;transform:translateX(20px)} to{opacity:1;transform:none} }
  .toast.success { border-color: rgba(0,255,136,.3); }
  .toast.error   { border-color: rgba(255,59,92,.3); }
  .toast.info    { border-color: rgba(0,229,255,.3); }

  /* CHECK LIST */
  .check-list { display: flex; flex-direction: column; gap: 8px; }
  .check-item { display: flex; align-items: center; gap: 10px; padding: 10px 14px; background: var(--surface2); border: 1px solid var(--border); border-radius: 10px; cursor: pointer; transition: border-color .2s; }
  .check-item:hover { border-color: rgba(0,229,255,.3); }
  .check-item.checked { border-color: rgba(0,229,255,.4); background: rgba(0,229,255,.05); }
  .check-box { width: 18px; height: 18px; border: 2px solid var(--border); border-radius: 5px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; transition: all .2s; }
  .check-item.checked .check-box { background: var(--accent); border-color: var(--accent); }
  .check-item.checked .check-box::after { content: '✓'; font-size: 11px; color: #000; font-weight: 700; }

  /* BADGE */
  .badge { display: inline-block; padding: 3px 10px; border-radius: 20px; font-size: 11px; font-weight: 700; font-family: var(--font-mono); }
  .badge-text     { background: rgba(0,229,255,.15); color: var(--accent); }
  .badge-photo    { background: rgba(124,58,237,.2);  color: #a78bfa; }
  .badge-audio    { background: rgba(255,184,0,.15);  color: var(--warn); }
  .badge-active   { background: rgba(0,255,136,.15);  color: var(--success); }
  .badge-inactive { background: rgba(90,100,120,.2);  color: var(--muted); }

  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .empty { text-align: center; padding: 40px; color: var(--muted); }
  .empty-icon { font-size: 36px; margin-bottom: 8px; }
  .empty p { font-size: 14px; }
  .section-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }

  @media(max-width: 640px) {
    .grid-2 { grid-template-columns: 1fr; }
    .tabs { overflow-x: auto; }
    .tab { flex: none; min-width: 100px; }
  }
</style>
</head>
<body>
<div class="container">

  <header>
    <div class="logo">🤖</div>
    <div>
      <h1>TeleBot <span>Pro</span></h1>
      <div style="font-size:13px;color:var(--muted);margin-top:2px">Painel de Controle de Promoções</div>
    </div>
    <div class="status-dot">
      <div class="dot" id="status-dot"></div>
      <span id="status-text">Não conectado</span>
    </div>
  </header>

  <div class="tabs">
    <button class="tab active" onclick="switchTab('config')"><span>⚙️</span> Configuração</button>
    <button class="tab" onclick="switchTab('groups')"><span>👥</span> Grupos</button>
    <button class="tab" onclick="switchTab('messages')"><span>✉️</span> Mensagens</button>
    <button class="tab" onclick="switchTab('schedules')"><span>⏰</span> Agendamentos</button>
  </div>

  <!-- CONFIG -->
  <div id="panel-config" class="panel active">
    <div class="card">
      <div class="card-title">Token do Bot Telegram</div>
      <div class="form-group">
        <label>Token (obtido no @BotFather)</label>
        <input type="password" id="token-input" placeholder="1234567890:ABCDefGhIJklMNopQRStuVWXyz">
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <button class="btn btn-primary" onclick="saveToken()">💾 Salvar Token</button>
        <button class="btn btn-ghost"   onclick="validateToken()">🔍 Validar Bot</button>
      </div>
      <div id="bot-info" style="display:none;margin-top:18px;padding:14px 18px;background:rgba(0,255,136,.07);border:1px solid rgba(0,255,136,.2);border-radius:10px;font-size:14px">
        ✅ Bot conectado: <strong id="bot-name"></strong> (@<span id="bot-username"></span>)
      </div>
    </div>
    <div class="card">
      <div class="card-title">🖥️ Rodar em Segundo Plano (sem fechar)</div>
      <div style="font-size:14px;color:var(--muted);line-height:1.9;font-family:var(--font-mono);margin-bottom:18px">
        Para enviar mensagens mesmo com o computador fechado ou sem ninguém logado,
        instale o bot como <strong style="color:var(--text)">serviço do sistema</strong> com um dos comandos abaixo:
      </div>
      <div id="service-cards" style="display:grid;gap:12px">

        <div style="background:var(--surface2);border:1px solid var(--border);border-radius:12px;padding:16px 20px">
          <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:var(--accent);font-weight:700;margin-bottom:10px">🐧 Linux (systemd)</div>
          <code style="font-size:13px;color:var(--warn);display:block;margin-bottom:6px">sudo python telebot.py --install</code>
          <div style="font-size:12px;color:var(--muted)">Instala e inicia automaticamente. Reinicia se cair. Inicia com o servidor.</div>
          <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">
            <code style="font-size:11px;color:var(--muted)">--status &nbsp; --uninstall</code>
          </div>
        </div>

        <div style="background:var(--surface2);border:1px solid var(--border);border-radius:12px;padding:16px 20px">
          <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:var(--accent);font-weight:700;margin-bottom:10px">🍎 macOS (launchd)</div>
          <code style="font-size:13px;color:var(--warn);display:block;margin-bottom:6px">python telebot.py --install</code>
          <div style="font-size:12px;color:var(--muted)">Instala como LaunchAgent. Inicia com o login do usuário automaticamente.</div>
        </div>

        <div style="background:var(--surface2);border:1px solid var(--border);border-radius:12px;padding:16px 20px">
          <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:var(--accent);font-weight:700;margin-bottom:10px">🪟 Windows (Task Scheduler)</div>
          <code style="font-size:13px;color:var(--warn);display:block;margin-bottom:6px">python telebot.py --install</code>
          <div style="font-size:12px;color:var(--muted)">Cria tarefa agendada que inicia com o Windows. Execute como Administrador.</div>
        </div>

        <div style="background:var(--surface2);border:1px solid var(--border);border-radius:12px;padding:16px 20px">
          <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:var(--success);font-weight:700;margin-bottom:10px">✅ Modo Background Manual</div>
          <code style="font-size:13px;color:var(--warn);display:block;margin-bottom:4px">python telebot.py --service</code>
          <div style="font-size:12px;color:var(--muted)">Roda sem abrir o browser. Logs em <strong style="color:var(--text)">telebot.log</strong>. Ideal para servidores VPS.</div>
          <code style="font-size:11px;color:var(--muted);display:block;margin-top:6px"># Linux/Mac em background permanente:<br>nohup python telebot.py --service &amp;</code>
        </div>

      </div>
    </div>

    <div class="card">
      <div class="card-title">Como Configurar</div>
      <div style="font-size:14px;color:var(--muted);line-height:1.9;font-family:var(--font-mono)">
        <div style="margin-bottom:12px"><span style="color:var(--accent)">1.</span> Fale com <strong style="color:var(--text)">@BotFather</strong> → use <code style="color:var(--warn)">/newbot</code> → copie o token</div>
        <div style="margin-bottom:12px"><span style="color:var(--accent)">2.</span> Adicione o bot como <strong style="color:var(--text)">administrador</strong> nos grupos</div>
        <div style="margin-bottom:12px"><span style="color:var(--accent)">3.</span> ID do grupo: adicione <strong style="color:var(--text)">@userinfobot</strong> no grupo (começa com <code style="color:var(--warn)">-100</code>)</div>
        <div><span style="color:var(--accent)">4.</span> Cadastre grupos → crie mensagens → defina agendamentos</div>
      </div>
    </div>
  </div>

  <!-- GRUPOS -->
  <div id="panel-groups" class="panel">
    <div class="card">
      <div class="card-title">Adicionar Grupo</div>
      <div class="grid-2">
        <div class="form-group" style="margin:0">
          <label>ID do Grupo</label>
          <input type="text" id="group-id" placeholder="-1001234567890">
        </div>
        <div class="form-group" style="margin:0">
          <label>Nome (para referência)</label>
          <input type="text" id="group-name" placeholder="Ex: Promoções VIP">
        </div>
      </div>
      <div style="margin-top:16px">
        <button class="btn btn-primary" onclick="addGroup()">➕ Adicionar Grupo</button>
      </div>
    </div>
    <div class="card">
      <div class="card-title">Grupos Cadastrados</div>
      <div id="groups-list" class="item-list">
        <div class="empty"><div class="empty-icon">👥</div><p>Nenhum grupo cadastrado ainda</p></div>
      </div>
    </div>
  </div>

  <!-- MENSAGENS -->
  <div id="panel-messages" class="panel">
    <div class="card">
      <div class="card-title">Nova Mensagem</div>
      <div class="form-group">
        <label>Nome da Mensagem</label>
        <input type="text" id="msg-name" placeholder="Ex: Promoção Fim de Semana">
      </div>
      <div class="form-group">
        <label>Tipo</label>
        <div class="type-selector">
          <div class="type-btn active" onclick="setMsgType('text',this)">📝 Texto</div>
          <div class="type-btn"        onclick="setMsgType('photo',this)">🖼️ Foto</div>
          <div class="type-btn"        onclick="setMsgType('audio',this)">🎵 Áudio</div>
        </div>
      </div>
      <div id="form-text">
        <div class="form-group">
          <label>Texto da Mensagem</label>
          <textarea id="msg-text" placeholder="Digite sua mensagem promocional aqui... 🎉🔥💥"></textarea>
        </div>
      </div>
      <div id="form-photo" style="display:none">
        <div class="form-group">
          <label>Imagem</label>
          <div class="file-drop" id="photo-drop">
            <input type="file" id="photo-file" accept="image/*" onchange="updateFileLabel('photo')">
            <div class="file-drop-icon">🖼️</div>
            <div class="file-drop-text" id="photo-label">Arraste ou <span>clique para escolher</span><br>JPG, PNG, GIF, WebP</div>
          </div>
        </div>
        <div class="form-group">
          <label>Legenda (opcional)</label>
          <textarea id="photo-caption" placeholder="Legenda da imagem..."></textarea>
        </div>
      </div>
      <div id="form-audio" style="display:none">
        <div class="form-group">
          <label>Arquivo de Áudio</label>
          <div class="file-drop" id="audio-drop">
            <input type="file" id="audio-file" accept="audio/*" onchange="updateFileLabel('audio')">
            <div class="file-drop-icon">🎵</div>
            <div class="file-drop-text" id="audio-label">Arraste ou <span>clique para escolher</span><br>MP3, OGG, WAV, M4A</div>
          </div>
        </div>
        <div class="form-group">
          <label>Legenda (opcional)</label>
          <textarea id="audio-caption" placeholder="Descrição do áudio..."></textarea>
        </div>
      </div>
      <button class="btn btn-primary" onclick="saveMessage()">💾 Salvar Mensagem</button>
    </div>
    <div class="card">
      <div class="card-title">Mensagens Salvas</div>
      <div id="messages-list" class="item-list">
        <div class="empty"><div class="empty-icon">✉️</div><p>Nenhuma mensagem ainda</p></div>
      </div>
    </div>
  </div>

  <!-- AGENDAMENTOS -->
  <div id="panel-schedules" class="panel">
    <div class="card">
      <div class="card-title">Novo Agendamento</div>
      <div class="form-group">
        <label>Nome do Agendamento</label>
        <input type="text" id="sched-name" placeholder="Ex: Promoção diária manhã">
      </div>
      <div class="form-group">
        <label>Mensagem</label>
        <select id="sched-message"><option value="">— Selecione uma mensagem —</option></select>
      </div>
      <div class="form-group">
        <label>Horário de Envio</label>
        <div class="time-inputs">
          <input type="number" id="sched-hour"   min="0" max="23" value="9">
          <div class="time-sep">:</div>
          <input type="number" id="sched-minute" min="0" max="59" value="0">
        </div>
      </div>
      <div class="form-group">
        <label>Dias da Semana <span style="font-size:11px;font-weight:400;text-transform:none">(vazio = todos)</span></label>
        <div class="days-grid">
          <div class="day-btn" data-day="mon" onclick="this.classList.toggle('active')">SEG</div>
          <div class="day-btn" data-day="tue" onclick="this.classList.toggle('active')">TER</div>
          <div class="day-btn" data-day="wed" onclick="this.classList.toggle('active')">QUA</div>
          <div class="day-btn" data-day="thu" onclick="this.classList.toggle('active')">QUI</div>
          <div class="day-btn" data-day="fri" onclick="this.classList.toggle('active')">SEX</div>
          <div class="day-btn" data-day="sat" onclick="this.classList.toggle('active')">SÁB</div>
          <div class="day-btn" data-day="sun" onclick="this.classList.toggle('active')">DOM</div>
        </div>
      </div>
      <div class="form-group">
        <label>Grupos de Destino <span style="font-size:11px;font-weight:400;text-transform:none">(vazio = todos)</span></label>
        <div id="sched-groups-list" class="check-list">
          <div style="font-size:13px;color:var(--muted)">Nenhum grupo cadastrado</div>
        </div>
      </div>
      <button class="btn btn-primary" onclick="saveSchedule()">⏰ Criar Agendamento</button>
    </div>
    <div class="card">
      <div class="card-title">Agendamentos Ativos</div>
      <div id="schedules-list" class="item-list">
        <div class="empty"><div class="empty-icon">⏰</div><p>Nenhum agendamento ainda</p></div>
      </div>
    </div>
    <div class="card">
      <div class="card-title">🚀 Envio Imediato (Teste)</div>
      <div class="form-group">
        <label>Mensagem para enviar agora</label>
        <select id="send-now-msg"><option value="">— Selecione —</option></select>
      </div>
      <button class="btn btn-success" onclick="sendNow()">📤 Enviar Agora para Todos os Grupos</button>
    </div>
  </div>

</div>
<div id="toast-container"></div>

<script>
let state = { groups:[], messages:[], schedules:[], token:'' };
let currentMsgType = 'text';

async function init() {
  const [cfg,groups,messages,schedules] = await Promise.all([
    fetch('/api/config').then(r=>r.json()),
    fetch('/api/groups').then(r=>r.json()),
    fetch('/api/messages').then(r=>r.json()),
    fetch('/api/schedules').then(r=>r.json()),
  ]);
  state = { token:cfg.token, groups, messages, schedules };
  if (cfg.token) { document.getElementById('token-input').value=cfg.token; checkBotStatus(cfg.token); }
  renderAll();
}

function switchTab(name) {
  const names = ['config','groups','messages','schedules'];
  document.querySelectorAll('.tab').forEach((t,i) => t.classList.toggle('active', names[i]===name));
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.getElementById('panel-'+name).classList.add('active');
}

async function saveToken() {
  const token = document.getElementById('token-input').value.trim();
  await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})});
  state.token = token; toast('Token salvo!','success'); checkBotStatus(token);
}
async function validateToken() {
  const token = document.getElementById('token-input').value.trim();
  if (!token) return toast('Digite o token primeiro','error');
  toast('Verificando...','info');
  const d = await fetch('/api/validate-token',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})}).then(r=>r.json());
  d.ok ? (showBotInfo(d.name,d.username), toast(`Bot @${d.username} conectado!`,'success')) : toast('Token inválido: '+d.error,'error');
}
async function checkBotStatus(token) {
  try { const d=await fetch('/api/validate-token',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})}).then(r=>r.json()); if(d.ok) showBotInfo(d.name,d.username); } catch(e){}
}
function showBotInfo(name,username) {
  document.getElementById('bot-name').textContent=name;
  document.getElementById('bot-username').textContent=username;
  document.getElementById('bot-info').style.display='block';
  document.getElementById('status-dot').className='dot online';
  document.getElementById('status-text').textContent='@'+username;
}

async function addGroup() {
  const id=document.getElementById('group-id').value.trim();
  const name=document.getElementById('group-name').value.trim()||id;
  if(!id) return toast('Informe o ID do grupo','error');
  const d=await fetch('/api/groups',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,name})}).then(r=>r.json());
  if(d.ok){ state.groups=state.groups.filter(g=>g.id!==id); state.groups.push(d.group); document.getElementById('group-id').value=''; document.getElementById('group-name').value=''; renderAll(); toast('Grupo adicionado!','success'); }
}
async function deleteGroup(id) {
  await fetch('/api/groups/'+encodeURIComponent(id),{method:'DELETE'});
  state.groups=state.groups.filter(g=>g.id!==id); renderAll(); toast('Grupo removido','info');
}

function setMsgType(type,el) {
  currentMsgType=type;
  document.querySelectorAll('.type-btn').forEach(b=>b.classList.remove('active')); el.classList.add('active');
  document.getElementById('form-text').style.display=type==='text'?'':'none';
  document.getElementById('form-photo').style.display=type==='photo'?'':'none';
  document.getElementById('form-audio').style.display=type==='audio'?'':'none';
}
function updateFileLabel(type) {
  const file=document.getElementById(type+'-file').files[0];
  if(file) document.getElementById(type+'-label').textContent='✅ '+file.name;
}
async function saveMessage() {
  const fd=new FormData();
  fd.append('name',document.getElementById('msg-name').value.trim()||'Mensagem');
  fd.append('type',currentMsgType);
  if(currentMsgType==='text'){
    const text=document.getElementById('msg-text').value.trim();
    if(!text) return toast('Digite o texto','error');
    fd.append('text',text);
  } else if(currentMsgType==='photo'){
    const f=document.getElementById('photo-file').files[0];
    if(!f) return toast('Selecione uma imagem','error');
    fd.append('file',f); fd.append('caption',document.getElementById('photo-caption').value);
  } else {
    const f=document.getElementById('audio-file').files[0];
    if(!f) return toast('Selecione um áudio','error');
    fd.append('file',f); fd.append('caption',document.getElementById('audio-caption').value);
  }
  const d=await fetch('/api/messages',{method:'POST',body:fd}).then(r=>r.json());
  if(d.ok){
    state.messages.push(d.message);
    ['msg-name','msg-text','photo-caption','audio-caption'].forEach(id=>document.getElementById(id).value='');
    document.getElementById('photo-label').innerHTML='Arraste ou <span>clique para escolher</span><br>JPG, PNG, GIF, WebP';
    document.getElementById('audio-label').innerHTML='Arraste ou <span>clique para escolher</span><br>MP3, OGG, WAV, M4A';
    renderAll(); toast('Mensagem salva!','success');
  }
}
async function deleteMessage(id) {
  await fetch('/api/messages/'+id,{method:'DELETE'});
  state.messages=state.messages.filter(m=>m.id!==id);
  state.schedules=state.schedules.filter(s=>s.message_id!==id);
  renderAll(); toast('Mensagem removida','info');
}

async function saveSchedule() {
  const name=document.getElementById('sched-name').value.trim()||'Agendamento';
  const message_id=document.getElementById('sched-message').value;
  if(!message_id) return toast('Selecione uma mensagem','error');
  const hour=parseInt(document.getElementById('sched-hour').value)||0;
  const minute=parseInt(document.getElementById('sched-minute').value)||0;
  const days=[...document.querySelectorAll('.day-btn.active')].map(d=>d.dataset.day);
  const group_ids=[...document.querySelectorAll('#sched-groups-list .check-item.checked')].map(e=>e.dataset.id);
  const d=await fetch('/api/schedules',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,message_id,hour,minute,days,group_ids})}).then(r=>r.json());
  if(d.ok){
    state.schedules.push(d.schedule);
    document.getElementById('sched-name').value=''; document.getElementById('sched-message').value='';
    document.querySelectorAll('.day-btn').forEach(b=>b.classList.remove('active'));
    document.querySelectorAll('#sched-groups-list .check-item').forEach(b=>b.classList.remove('checked'));
    renderAll(); toast('Agendamento criado!','success');
  }
}
async function deleteSchedule(id) {
  await fetch('/api/schedules/'+id,{method:'DELETE'});
  state.schedules=state.schedules.filter(s=>s.id!==id); renderAll(); toast('Agendamento removido','info');
}
async function toggleSchedule(id,active) {
  await fetch('/api/schedules/'+id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({active})});
  const s=state.schedules.find(s=>s.id===id); if(s) s.active=active;
  renderAll(); toast(active?'Agendamento ativado':'Agendamento pausado','info');
}
async function sendNow() {
  const message_id=document.getElementById('send-now-msg').value;
  if(!message_id) return toast('Selecione uma mensagem','error');
  if(!state.token) return toast('Configure o token primeiro','error');
  toast('Enviando...','info');
  const d=await fetch('/api/send-now',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message_id})}).then(r=>r.json());
  d.ok ? toast('✅ Enviado para '+d.sent_to+' grupo(s)!','success') : toast('Erro: '+d.error,'error');
}

function renderAll() { renderGroups(); renderMessages(); renderSchedules(); renderSelects(); }
function esc(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

function renderGroups() {
  const el=document.getElementById('groups-list');
  if(!state.groups.length){ el.innerHTML='<div class="empty"><div class="empty-icon">👥</div><p>Nenhum grupo cadastrado ainda</p></div>'; return; }
  el.innerHTML=state.groups.map(g=>`
    <div class="list-item">
      <div class="item-icon group">👥</div>
      <div class="item-info"><div class="item-name">${esc(g.name)}</div><div class="item-meta">${esc(g.id)}</div></div>
      <div class="item-actions"><button class="btn btn-danger btn-sm" onclick="deleteGroup('${esc(g.id)}')">🗑</button></div>
    </div>`).join('');
}
function renderMessages() {
  const el=document.getElementById('messages-list');
  if(!state.messages.length){ el.innerHTML='<div class="empty"><div class="empty-icon">✉️</div><p>Nenhuma mensagem ainda</p></div>'; return; }
  const icons={text:'📝',photo:'🖼️',audio:'🎵'};
  el.innerHTML=state.messages.map(m=>`
    <div class="list-item">
      <div class="item-icon ${m.type}">${icons[m.type]||'📝'}</div>
      <div class="item-info">
        <div class="item-name">${esc(m.name)}</div>
        <div class="item-meta"><span class="badge badge-${m.type}">${m.type.toUpperCase()}</span>&nbsp;${m.type==='text'?esc((m.text||'').slice(0,40))+(m.text?.length>40?'…':''):esc(m.file||'')}</div>
      </div>
      <div class="item-actions"><button class="btn btn-danger btn-sm" onclick="deleteMessage('${m.id}')">🗑</button></div>
    </div>`).join('');
}
function renderSchedules() {
  const el=document.getElementById('schedules-list');
  if(!state.schedules.length){ el.innerHTML='<div class="empty"><div class="empty-icon">⏰</div><p>Nenhum agendamento ainda</p></div>'; return; }
  const dn={mon:'Seg',tue:'Ter',wed:'Qua',thu:'Qui',fri:'Sex',sat:'Sáb',sun:'Dom'};
  el.innerHTML=state.schedules.map(s=>{
    const msg=state.messages.find(m=>m.id===s.message_id);
    const days=s.days?.length?s.days.map(d=>dn[d]).join(', '):'Todos os dias';
    const groups=s.group_ids?.length?s.group_ids.length+' grupo(s)':'Todos os grupos';
    const h=String(s.hour).padStart(2,'0'), m=String(s.minute).padStart(2,'0');
    return `<div class="list-item">
      <div class="item-icon schedule">⏰</div>
      <div class="item-info">
        <div class="item-name">${esc(s.name)}&nbsp;<span class="badge badge-${s.active?'active':'inactive'}">${s.active?'ATIVO':'PAUSADO'}</span></div>
        <div class="item-meta">🕐 ${h}:${m} &nbsp;·&nbsp; 📅 ${days} &nbsp;·&nbsp; ${esc(msg?.name||'—')} &nbsp;·&nbsp; ${groups}</div>
      </div>
      <div class="item-actions">
        <div class="toggle ${s.active?'on':''}" onclick="toggleSchedule('${s.id}',${!s.active})"></div>
        <button class="btn btn-danger btn-sm" onclick="deleteSchedule('${s.id}')">🗑</button>
      </div>
    </div>`;
  }).join('');
}
function renderSelects() {
  const opts=state.messages.map(m=>`<option value="${m.id}">${esc(m.name)} (${m.type})</option>`).join('');
  document.getElementById('sched-message').innerHTML='<option value="">— Selecione —</option>'+opts;
  document.getElementById('send-now-msg').innerHTML='<option value="">— Selecione —</option>'+opts;
  const gl=document.getElementById('sched-groups-list');
  if(!state.groups.length){ gl.innerHTML='<div style="font-size:13px;color:var(--muted)">Nenhum grupo cadastrado</div>'; return; }
  gl.innerHTML=state.groups.map(g=>`
    <div class="check-item" data-id="${esc(g.id)}" onclick="this.classList.toggle('checked')">
      <div class="check-box"></div>
      <div><div style="font-size:14px;font-weight:600">${esc(g.name)}</div><div style="font-size:11px;color:var(--muted);font-family:var(--font-mono)">${esc(g.id)}</div></div>
    </div>`).join('');
}
function toast(msg,type='info') {
  const icons={success:'✅',error:'❌',info:'ℹ️'};
  const el=document.createElement('div'); el.className='toast '+type;
  el.innerHTML='<span>'+icons[type]+'</span><span>'+msg+'</span>';
  document.getElementById('toast-container').appendChild(el);
  setTimeout(()=>el.remove(),3500);
}
['photo-drop','audio-drop'].forEach(id=>{
  const el=document.getElementById(id); if(!el) return;
  el.addEventListener('dragover',e=>{e.preventDefault();el.classList.add('drag')});
  el.addEventListener('dragleave',()=>el.classList.remove('drag'));
  el.addEventListener('drop',e=>{e.preventDefault();el.classList.remove('drag')});
});
init();
</script>
</body>
</html>"""

# ─────────────────────────────────────────────────────────────────
# Rotas Flask
# ─────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return Response(HTML, mimetype="text/html")

@app.route("/uploads/<filename>")
def uploads(filename):
    return send_from_directory(str(UPLOAD_DIR), filename)

@app.route("/api/config", methods=["GET","POST"])
def api_config():
    cfg = load()
    if request.method == "POST":
        cfg["token"] = request.json.get("token", cfg["token"])
        save(cfg); return jsonify({"ok": True})
    return jsonify({"token": cfg["token"]})

@app.route("/api/validate-token", methods=["POST"])
def api_validate():
    token = request.json.get("token","")
    loop = asyncio.new_event_loop()
    try:
        me = loop.run_until_complete(Bot(token=token).get_me())
        return jsonify({"ok":True,"username":me.username,"name":me.first_name})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})
    finally:
        loop.close()

@app.route("/api/groups", methods=["GET","POST"])
def api_groups():
    cfg = load()
    if request.method == "POST":
        d = request.json
        group = {"id": d["id"], "name": d.get("name", d["id"])}
        cfg["groups"] = [g for g in cfg["groups"] if g["id"] != group["id"]]
        cfg["groups"].append(group); save(cfg)
        return jsonify({"ok":True,"group":group})
    return jsonify(cfg["groups"])

@app.route("/api/groups/<path:gid>", methods=["DELETE"])
def api_del_group(gid):
    cfg = load()
    cfg["groups"] = [g for g in cfg["groups"] if g["id"] != gid]
    save(cfg); return jsonify({"ok":True})

@app.route("/api/messages", methods=["GET","POST"])
def api_messages():
    cfg = load()
    if request.method == "POST":
        mid   = str(uuid.uuid4())[:8]
        mtype = request.form.get("type","text")
        msg   = {"id":mid,"name":request.form.get("name",f"Mensagem {len(cfg['messages'])+1}"),
                 "type":mtype,"created":int(time.time())}
        if mtype == "text":
            msg["text"] = request.form.get("text","")
        else:
            f = request.files.get("file")
            if f:
                fname = f"{mid}_{f.filename}"
                f.save(UPLOAD_DIR / fname); msg["file"] = fname
            msg["caption"] = request.form.get("caption","")
        cfg["messages"].append(msg); save(cfg)
        return jsonify({"ok":True,"message":msg})
    return jsonify(cfg["messages"])

@app.route("/api/messages/<mid>", methods=["DELETE"])
def api_del_msg(mid):
    cfg = load()
    msg = next((m for m in cfg["messages"] if m["id"]==mid), None)
    if msg and msg.get("file"):
        p = UPLOAD_DIR / msg["file"]
        if p.exists(): p.unlink()
    cfg["messages"]  = [m for m in cfg["messages"]  if m["id"] != mid]
    cfg["schedules"] = [s for s in cfg["schedules"] if s["message_id"] != mid]
    save(cfg); rebuild(); return jsonify({"ok":True})

@app.route("/api/schedules", methods=["GET","POST"])
def api_schedules():
    cfg = load()
    if request.method == "POST":
        d = request.json
        s = {"id":str(uuid.uuid4())[:8],"name":d.get("name","Agendamento"),
             "message_id":d["message_id"],"group_ids":d.get("group_ids",[]),
             "hour":int(d["hour"]),"minute":int(d["minute"]),
             "days":d.get("days",[]),"active":True}
        cfg["schedules"].append(s); save(cfg); rebuild()
        return jsonify({"ok":True,"schedule":s})
    return jsonify(cfg["schedules"])

@app.route("/api/schedules/<sid>", methods=["DELETE","PATCH"])
def api_manage_sched(sid):
    cfg = load()
    if request.method == "DELETE":
        cfg["schedules"] = [s for s in cfg["schedules"] if s["id"] != sid]
        save(cfg); rebuild(); return jsonify({"ok":True})
    for s in cfg["schedules"]:
        if s["id"] == sid: s.update(request.json); break
    save(cfg); rebuild(); return jsonify({"ok":True})

@app.route("/api/send-now", methods=["POST"])
def api_send_now():
    d     = request.json
    cfg   = load()
    token = cfg["token"]
    msg   = next((m for m in cfg["messages"] if m["id"]==d["message_id"]), None)
    gids  = d.get("group_ids") or [g["id"] for g in cfg["groups"]]
    if not token or not msg:
        return jsonify({"ok":False,"error":"Token ou mensagem não encontrado"})
    for gid in gids:
        threading.Thread(target=_send_sync, args=(token,gid,msg), daemon=True).start()
    return jsonify({"ok":True,"sent_to":len(gids)})

# ─────────────────────────────────────────────────────────────────
# Gerenciador de Serviço do Sistema
# ─────────────────────────────────────────────────────────────────
SCRIPT_PATH = Path(__file__).resolve()
PYTHON_PATH = Path(sys.executable).resolve()
SERVICE_NAME = "TeleBotPro"

def _svc_linux_install():
    service_file = f"""\
[Unit]
Description=TeleBot Pro — Telegram Promo Scheduler
After=network.target

[Service]
Type=simple
ExecStart={PYTHON_PATH} {SCRIPT_PATH} --service
WorkingDirectory={SCRIPT_PATH.parent}
Restart=always
RestartSec=5
StandardOutput=append:{SCRIPT_PATH.parent}/telebot.log
StandardError=append:{SCRIPT_PATH.parent}/telebot.log

[Install]
WantedBy=multi-user.target
"""
    dest = Path(f"/etc/systemd/system/{SERVICE_NAME.lower()}.service")
    try:
        dest.write_text(service_file)
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "enable", SERVICE_NAME.lower()], check=True)
        subprocess.run(["systemctl", "start",  SERVICE_NAME.lower()], check=True)
        print(f"✅ Serviço instalado e iniciado! ({dest})")
        print(f"   Logs: tail -f {SCRIPT_PATH.parent}/telebot.log")
        print(f"   Status: systemctl status {SERVICE_NAME.lower()}")
    except PermissionError:
        print("❌ Execute com sudo: sudo python telebot.py --install")

def _svc_linux_uninstall():
    name = SERVICE_NAME.lower()
    try:
        subprocess.run(["systemctl", "stop",    name], check=False)
        subprocess.run(["systemctl", "disable", name], check=False)
        p = Path(f"/etc/systemd/system/{name}.service")
        if p.exists(): p.unlink()
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        print("✅ Serviço removido com sucesso.")
    except PermissionError:
        print("❌ Execute com sudo: sudo python telebot.py --uninstall")

def _svc_linux_status():
    subprocess.run(["systemctl", "status", SERVICE_NAME.lower()])

def _svc_mac_install():
    plist_label = f"com.telebot.pro"
    plist_path  = Path.home() / f"Library/LaunchAgents/{plist_label}.plist"
    log_path    = SCRIPT_PATH.parent / "telebot.log"
    plist = f"""\
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>             <string>{plist_label}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{PYTHON_PATH}</string>
    <string>{SCRIPT_PATH}</string>
    <string>--service</string>
  </array>
  <key>WorkingDirectory</key>  <string>{SCRIPT_PATH.parent}</string>
  <key>RunAtLoad</key>         <true/>
  <key>KeepAlive</key>         <true/>
  <key>StandardOutPath</key>   <string>{log_path}</string>
  <key>StandardErrorPath</key> <string>{log_path}</string>
</dict>
</plist>
"""
    plist_path.parent.mkdir(parents=True, exist_ok=True)
    plist_path.write_text(plist)
    subprocess.run(["launchctl", "load", "-w", str(plist_path)], check=True)
    print(f"✅ Serviço instalado! Iniciará automaticamente ao ligar o Mac.")
    print(f"   Logs: tail -f {log_path}")

def _svc_mac_uninstall():
    plist_path = Path.home() / "Library/LaunchAgents/com.telebot.pro.plist"
    if plist_path.exists():
        subprocess.run(["launchctl", "unload", "-w", str(plist_path)], check=False)
        plist_path.unlink()
        print("✅ Serviço removido.")
    else:
        print("⚠️  Serviço não encontrado.")

def _svc_mac_status():
    r = subprocess.run(["launchctl", "list", "com.telebot.pro"], capture_output=True, text=True)
    print(r.stdout if r.returncode == 0 else "⚠️  Serviço não está rodando.")

def _svc_windows_install():
    try:
        import winreg
    except ImportError:
        print("❌ Não é Windows."); return

    bat_path = SCRIPT_PATH.parent / "telebot_service.bat"
    log_path = SCRIPT_PATH.parent / "telebot.log"
    bat_path.write_text(
        f'@echo off\n"{PYTHON_PATH}" "{SCRIPT_PATH}" --service >> "{log_path}" 2>&1\n'
    )
    # Usa o Task Scheduler do Windows para rodar na inicialização
    task_xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>TeleBot Pro Promo Scheduler</Description></RegistrationInfo>
  <Triggers>
    <LogonTrigger><Enabled>true</Enabled></LogonTrigger>
  </Triggers>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure>
      <Interval>PT1M</Interval><Count>999</Count>
    </RestartOnFailure>
  </Settings>
  <Actions>
    <Exec>
      <Command>{PYTHON_PATH}</Command>
      <Arguments>"{SCRIPT_PATH}" --service</Arguments>
      <WorkingDirectory>{SCRIPT_PATH.parent}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""
    xml_path = SCRIPT_PATH.parent / "telebot_task.xml"
    xml_path.write_text(task_xml, encoding="utf-16")
    r = subprocess.run(
        ["schtasks", "/Create", "/TN", SERVICE_NAME, "/XML", str(xml_path), "/F"],
        capture_output=True, text=True
    )
    xml_path.unlink(missing_ok=True)
    if r.returncode == 0:
        subprocess.run(["schtasks", "/Run", "/TN", SERVICE_NAME], check=False)
        print("✅ Tarefa agendada criada! O bot iniciará automaticamente com o Windows.")
        print(f"   Logs: {log_path}")
    else:
        print(f"❌ Erro: {r.stderr}\nTente executar como Administrador.")

def _svc_windows_uninstall():
    r = subprocess.run(["schtasks", "/Delete", "/TN", SERVICE_NAME, "/F"],
                       capture_output=True, text=True)
    print("✅ Tarefa removida." if r.returncode == 0 else f"❌ {r.stderr}")

def _svc_windows_status():
    r = subprocess.run(["schtasks", "/Query", "/TN", SERVICE_NAME, "/FO", "LIST"],
                       capture_output=True, text=True)
    print(r.stdout if r.returncode == 0 else "⚠️  Serviço não encontrado.")


def install_service():
    s = platform.system()
    if s == "Linux":   _svc_linux_install()
    elif s == "Darwin": _svc_mac_install()
    elif s == "Windows": _svc_windows_install()
    else: print(f"❌ Sistema não suportado: {s}")

def uninstall_service():
    s = platform.system()
    if s == "Linux":   _svc_linux_uninstall()
    elif s == "Darwin": _svc_mac_uninstall()
    elif s == "Windows": _svc_windows_uninstall()

def service_status():
    s = platform.system()
    if s == "Linux":   _svc_linux_status()
    elif s == "Darwin": _svc_mac_status()
    elif s == "Windows": _svc_windows_status()

# ─────────────────────────────────────────────────────────────────
# Inicialização
# ─────────────────────────────────────────────────────────────────
def open_browser():
    time.sleep(1.2)
    webbrowser.open("http://localhost:5000")

def run_server(with_browser=True):
    if with_browser:
        print("\n" + "="*52)
        print("  🤖  TeleBot Pro")
        print("  🌐  Abrindo interface em http://localhost:5000")
        print("  ⏹   Pressione Ctrl+C para encerrar")
        print("="*52 + "\n")
        threading.Thread(target=open_browser, daemon=True).start()
    else:
        # Modo serviço — configura log para arquivo
        log_path = SCRIPT_PATH.parent / "telebot.log"
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
            handlers=[logging.FileHandler(log_path), logging.StreamHandler()]
        )
        logging.info("🤖 TeleBot Pro iniciado em modo serviço (background)")
        logging.info(f"🌐 Interface disponível em http://localhost:5000")
    try:
        app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)
    except KeyboardInterrupt:
        if with_browser:
            print("\n👋 Encerrado.\n")
        scheduler.shutdown(wait=False)

if __name__ == "__main__":
    args = sys.argv[1:]

    if "--install" in args:
        install_service()
    elif "--uninstall" in args:
        uninstall_service()
    elif "--status" in args:
        service_status()
    elif "--service" in args:
        # Roda sem abrir o browser (modo daemon/background)
        run_server(with_browser=False)
    else:
        # Modo normal: abre o browser
        run_server(with_browser=True)