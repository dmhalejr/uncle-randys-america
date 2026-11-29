"""
Uncle Randy's America — FastAPI web server + daily scheduler.
Runs on port 8080 inside the Sprite.
"""
import logging
import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

import belief_graph
import randy_core
from ingest import run_daily_ingest
from state import load_state, save_state

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()

INGEST_KEY = os.getenv("INGEST_KEY", "")

# Simple in-memory IP rate limiter for /api/ask
_ask_log: dict[str, list[float]] = defaultdict(list)
_RATE_WINDOW = 600   # 10-minute sliding window
_RATE_MAX    = 5     # max questions per IP per window

def _allow_ask(ip: str) -> bool:
    now = time.time()
    cutoff = now - _RATE_WINDOW
    _ask_log[ip] = [t for t in _ask_log[ip] if t > cutoff]
    if len(_ask_log[ip]) >= _RATE_MAX:
        return False
    _ask_log[ip].append(now)
    return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    state = load_state()
    if not state.get("started_at"):
        state["started_at"] = datetime.now(timezone.utc).isoformat()
        save_state(state)
        try:
            belief_graph.ensure_index()
            log.info("Pinecone index ready")
        except Exception:
            log.exception("Could not ensure Pinecone index")

    scheduler.add_job(run_daily_ingest, "cron", hour=8, minute=0, id="daily_ingest")
    scheduler.start()
    log.info("Scheduler started — daily ingest at 08:00 UTC")
    yield
    scheduler.shutdown()


app = FastAPI(lifespan=lifespan)

_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://unpkg.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none';"
)

@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = _CSP
    return response


# ── API ──────────────────────────────────────────────────────────────────────

@app.get("/api/state")
def api_state():
    return load_state()


@app.post("/api/ingest")
async def api_ingest(background_tasks: BackgroundTasks,
                     x_ingest_key: str = Header(default="")):
    """Trigger a manual ingest — requires X-Ingest-Key header when INGEST_KEY is set."""
    if INGEST_KEY and x_ingest_key != INGEST_KEY:
        raise HTTPException(403, "Forbidden")
    background_tasks.add_task(run_daily_ingest)
    return {"status": "started"}


class AskRequest(BaseModel):
    question: str


@app.post("/api/ask")
def api_ask(req: AskRequest, request: Request):
    if not req.question.strip():
        raise HTTPException(400, "Question required")
    if len(req.question) > 500:
        raise HTTPException(400, "Question too long")
    ip = request.client.host if request.client else "unknown"
    if not _allow_ask(ip):
        raise HTTPException(429, "Randy can only handle so many questions at once. Try again in a few minutes.")
    beliefs = belief_graph.get_relevant_beliefs(req.question, top_k=8)
    answer = randy_core.answer_question(req.question, beliefs)
    return {"answer": answer, "beliefs_used": len(beliefs)}


@app.get("/api/worldview")
def api_worldview():
    beliefs = belief_graph.get_all_beliefs(limit=100)
    return {"beliefs": beliefs}


# ── UI ───────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(HTML)


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Uncle Randy's America</title>
<script src="https://unpkg.com/htmx.org@1.9.12/dist/htmx.min.js"
        integrity="sha384-ujb1lZYygJmzgSwoxRggbCHcjc0rB2XoQrxeTUQyRjrOnlCoYta87iKBWq3EsdM2"
        crossorigin="anonymous"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=UnifrakturMaguntia&family=Special+Elite&family=Libre+Baskerville:ital,wght@0,400;0,700;1,400&family=Courier+Prime:ital,wght@0,400;0,700;1,400&display=swap" rel="stylesheet">
<style>
:root {
  --paper:      #f0e6c8;
  --paper-dark: #e4d8b4;
  --paper-aged: #e8dbb8;
  --ink:        #18100a;
  --ink-mid:    #3d2b14;
  --ink-faded:  #6b4f2a;
  --red:        #8b1a1a;
  --red-bright: #cc2222;
  --rule:       #6b4f2a;
  --rule-lt:    #c4a870;
  --purple:     #5a1a7a;
  --purple-lt:  #9966cc;
  --green-ink:  #1a4a1a;
}

* { box-sizing: border-box; margin: 0; padding: 0; }

body {
  background: #c8b890;
  color: var(--ink);
  font-family: 'Libre Baskerville', Georgia, serif;
  font-size: 14px;
  line-height: 1.55;
}

/* Paper texture overlay */
body::before {
  content: '';
  position: fixed;
  inset: 0;
  background-image:
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='200' height='200'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.75' numOctaves='4' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3C/filter%3E%3Crect width='200' height='200' filter='url(%23n)' opacity='0.055'/%3E%3C/svg%3E");
  pointer-events: none;
  z-index: 999;
}

.page-wrap {
  max-width: 1100px;
  margin: 0 auto;
  background: var(--paper);
  box-shadow: -4px 0 20px rgba(0,0,0,0.35), 4px 0 20px rgba(0,0,0,0.35);
  position: relative;
}

/* ── TICKER ─────────────────────────────────────────────── */
.ticker-wrap {
  background: var(--ink);
  color: var(--paper);
  display: flex;
  align-items: stretch;
  overflow: hidden;
  border-bottom: 3px solid var(--red);
}
.ticker-label {
  background: var(--red);
  color: #fff;
  font-family: 'Special Elite', cursive;
  font-size: 11px;
  letter-spacing: 2px;
  padding: 5px 12px;
  white-space: nowrap;
  flex-shrink: 0;
  display: flex;
  align-items: center;
}
.ticker-track { overflow: hidden; flex: 1; padding: 5px 0; }
.ticker-text {
  display: inline-block;
  white-space: nowrap;
  animation: ticker 100s linear infinite;
  font-family: 'Special Elite', cursive;
  font-size: 11px;
  letter-spacing: 1px;
  padding-left: 60px;
}
.ticker-wrap:hover .ticker-text { animation-play-state: paused; cursor: default; }
@keyframes ticker { from { transform: translateX(100vw); } to { transform: translateX(-100%); } }

/* ── MASTHEAD ────────────────────────────────────────────── */
.masthead {
  padding: 10px 20px 0;
  border-bottom: 5px double var(--ink);
  position: relative;
  overflow: hidden;
}
/* Coffee stain */
.masthead::after {
  content: '';
  position: absolute;
  width: 110px; height: 110px;
  background: radial-gradient(circle, rgba(90,55,10,0.13) 0%, rgba(90,55,10,0.05) 55%, transparent 70%);
  border-radius: 50%;
  top: 8px; right: 12%;
  pointer-events: none;
}
.masthead-topbar {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  font-family: 'Special Elite', cursive;
  font-size: 10px;
  letter-spacing: 1px;
  color: var(--ink-mid);
  border-bottom: 1px solid var(--rule);
  padding-bottom: 5px;
  margin-bottom: 4px;
}
.masthead-price {
  border: 1px solid var(--ink-mid);
  padding: 1px 6px;
  font-size: 10px;
}
.masthead-title {
  font-family: 'UnifrakturMaguntia', cursive;
  font-size: clamp(44px, 9vw, 96px);
  line-height: 0.88;
  color: var(--ink);
  text-align: center;
  letter-spacing: -1px;
  padding: 6px 0 4px;
}
.masthead-rule {
  border: none;
  border-top: 1px solid var(--rule);
  border-bottom: 1px solid var(--rule);
  height: 5px;
  margin: 5px 0;
}
.masthead-sub {
  text-align: center;
  font-style: italic;
  font-size: 12px;
  color: var(--ink-faded);
  padding-bottom: 6px;
}
.masthead-statsbar {
  text-align: center;
  font-family: 'Special Elite', cursive;
  font-size: 11px;
  letter-spacing: 1px;
  color: var(--ink-mid);
  padding: 5px 0 8px;
  border-top: 1px solid var(--rule-lt);
}

/* ── SECTION RULES ───────────────────────────────────────── */
.section-rule {
  font-family: 'Special Elite', cursive;
  font-size: 9px;
  letter-spacing: 3px;
  text-transform: uppercase;
  color: var(--ink-faded);
  border-top: 2px solid var(--ink);
  border-bottom: 1px solid var(--rule);
  padding: 3px 0 2px;
  margin-bottom: 10px;
}

/* ── FRONT PAGE COLUMNS ──────────────────────────────────── */
.front-grid {
  display: grid;
  grid-template-columns: 220px 1fr 200px;
  border-bottom: 3px double var(--ink);
}
.col-left  { padding: 12px 14px; border-right: 1px solid var(--rule); }
.col-mid   { padding: 12px 14px; }
.col-right { padding: 12px 14px; border-left: 1px solid var(--rule); }

/* ── ASK RANDY (left col) ────────────────────────────────── */
.ask-preamble {
  font-size: 11px;
  font-style: italic;
  color: var(--ink-faded);
  margin-bottom: 10px;
  line-height: 1.5;
}
.ask-input {
  width: 100%;
  background: #fff9f0;
  border: 1px solid var(--rule);
  padding: 6px 8px;
  font-family: 'Libre Baskerville', serif;
  font-size: 12px;
  color: var(--ink);
  outline: none;
  margin-bottom: 5px;
  display: block;
}
.ask-input:focus { border-color: var(--ink); }
.ask-btn {
  background: var(--ink);
  color: var(--paper);
  font-family: 'Special Elite', cursive;
  font-size: 11px;
  letter-spacing: 2px;
  padding: 5px 14px;
  border: none;
  cursor: pointer;
  text-transform: uppercase;
  display: block;
  width: 100%;
}
.ask-btn:hover { background: var(--ink-mid); }
.ask-thinking {
  font-size: 11px;
  font-style: italic;
  color: var(--ink-faded);
  margin-top: 6px;
  animation: blink 1.2s step-end infinite;
  display: none;
}
@keyframes blink { 0%,100%{opacity:1} 50%{opacity:0} }
.ask-answer {
  margin-top: 10px;
  font-style: italic;
  font-size: 12.5px;
  color: var(--ink);
  line-height: 1.65;
  border-left: 2px solid var(--rule-lt);
  padding-left: 8px;
  min-height: 40px;
}
.ask-meta {
  font-size: 10px;
  font-style: normal;
  letter-spacing: 1px;
  text-transform: uppercase;
  color: var(--ink-faded);
  display: block;
  margin-bottom: 4px;
}

/* ── STORY CARDS (center col) ────────────────────────────── */
.story-card {
  margin-bottom: 16px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--rule-lt);
  position: relative;
}
.story-card:last-child { border-bottom: none; margin-bottom: 0; }
.story-stamp {
  display: inline-block;
  border: 2px solid var(--red);
  color: var(--red);
  font-family: 'Special Elite', cursive;
  font-size: 9px;
  letter-spacing: 2px;
  padding: 1px 7px;
  transform: rotate(-1.5deg);
  margin-bottom: 5px;
}
.story-hed {
  font-family: 'Special Elite', cursive;
  font-size: 19px;
  line-height: 1.1;
  color: var(--ink);
  margin-bottom: 3px;
}
.story-byline {
  font-size: 9.5px;
  letter-spacing: 1px;
  text-transform: uppercase;
  color: var(--ink-faded);
  border-top: 1px solid var(--rule-lt);
  border-bottom: 1px solid var(--rule-lt);
  padding: 2px 0;
  margin-bottom: 7px;
}
.story-real {
  font-size: 11px;
  color: var(--green-ink);
  border-left: 3px solid #3a7a3a;
  padding: 3px 0 3px 8px;
  margin-bottom: 7px;
  line-height: 1.45;
}
.story-real a {
  color: #1a3a7a;
  font-size: 10px;
  text-decoration: underline;
  margin-left: 4px;
}
.story-randy {
  font-style: italic;
  font-size: 13px;
  color: var(--ink);
  line-height: 1.6;
  margin-bottom: 6px;
}
.story-belief {
  display: inline-block;
  font-size: 10px;
  color: var(--ink-faded);
  border: 1px dashed var(--rule-lt);
  padding: 2px 7px;
  font-style: normal;
}
.conspiracy-box {
  background: #f4eeff;
  border: 1px solid var(--purple-lt);
  border-left: 4px solid var(--purple);
  padding: 7px 10px;
  margin-top: 8px;
  font-size: 11.5px;
  color: var(--purple);
  font-style: italic;
  line-height: 1.5;
}
.conspiracy-label {
  font-family: 'Special Elite', cursive;
  font-size: 9px;
  letter-spacing: 2px;
  text-transform: uppercase;
  color: var(--purple);
  display: block;
  margin-bottom: 3px;
  font-style: normal;
}

/* ── VITALS (right col) ──────────────────────────────────── */
.vital-block {
  border-bottom: 1px solid var(--rule-lt);
  padding: 7px 0;
  text-align: center;
}
.vital-num {
  font-family: 'Special Elite', cursive;
  font-size: 36px;
  line-height: 1;
  color: var(--ink);
}
.vital-label {
  font-size: 9px;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  color: var(--ink-faded);
  margin-top: 1px;
}
.vital-last {
  font-size: 10px;
  color: var(--ink-faded);
  font-style: italic;
  padding: 6px 0 0;
  line-height: 1.4;
}

/* Ingest trigger */
.ingest-wrap { margin-top: 14px; border-top: 1px solid var(--rule-lt); padding-top: 10px; }
.ingest-btn {
  background: var(--ink);
  color: var(--paper);
  font-family: 'Special Elite', cursive;
  font-size: 10px;
  letter-spacing: 2px;
  padding: 5px 10px;
  border: none;
  cursor: pointer;
  text-transform: uppercase;
  width: 100%;
}
.ingest-btn:hover { background: var(--ink-mid); }

/* ── WORLDVIEW / CLASSIFIEDS ─────────────────────────────── */
.classifieds-head {
  padding: 8px 20px 6px;
  border-top: 3px solid var(--ink);
  border-bottom: 1px solid var(--rule);
  display: flex;
  align-items: baseline;
  gap: 12px;
}
.classifieds-head h2 {
  font-family: 'Special Elite', cursive;
  font-size: 14px;
  letter-spacing: 1px;
  text-transform: uppercase;
}
.classifieds-head p {
  font-size: 11px;
  font-style: italic;
  color: var(--ink-faded);
}
.classifieds-grid {
  padding: 10px 20px 14px;
  column-count: 3;
  column-gap: 18px;
  column-rule: 1px solid var(--rule-lt);
  border-bottom: 2px solid var(--ink);
}
.classified-item {
  break-inside: avoid;
  font-size: 11.5px;
  padding: 5px 0;
  border-bottom: 1px dotted var(--rule-lt);
  line-height: 1.45;
}
.classified-pin { color: var(--red); font-weight: bold; }
.classified-meta { font-size: 9.5px; color: var(--ink-faded); display: block; margin-top: 1px; }

.conspiracy-classifieds-head {
  padding: 7px 20px 5px;
  background: #ede8f4;
  border-top: 2px solid var(--purple);
  border-bottom: 1px solid var(--purple-lt);
  font-family: 'Special Elite', cursive;
  font-size: 12px;
  letter-spacing: 1px;
  text-transform: uppercase;
  color: var(--purple);
}
.conspiracy-classifieds-grid {
  padding: 10px 20px 14px;
  background: #f8f4ff;
  column-count: 2;
  column-gap: 18px;
  column-rule: 1px solid var(--purple-lt);
  border-bottom: 3px double var(--purple);
}
.conspiracy-item {
  break-inside: avoid;
  font-size: 11.5px;
  font-style: italic;
  color: var(--purple);
  padding: 5px 0;
  border-bottom: 1px dotted var(--purple-lt);
  line-height: 1.45;
}
.conspiracy-item-meta { font-size: 9.5px; color: var(--purple-lt); display: block; margin-top: 1px; font-style: normal; }

/* ── FOOTER ──────────────────────────────────────────────── */
.paper-footer {
  text-align: center;
  padding: 10px 20px;
  border-top: 5px double var(--ink);
  font-family: 'Special Elite', cursive;
  font-size: 10px;
  letter-spacing: 1.5px;
  color: var(--ink-faded);
}

/* ── RESPONSIVE ──────────────────────────────────────────── */
@media (max-width: 800px) {
  .front-grid { grid-template-columns: 1fr; }
  .col-left, .col-right { border: none; border-top: 1px solid var(--rule); }
  .col-right { order: -1; }
  .classifieds-grid { column-count: 1; }
  .conspiracy-classifieds-grid { column-count: 1; }
  .masthead-title { font-size: 48px; }
}
</style>
</head>
<body>
<div class="page-wrap">

<!-- TICKER -->
<div class="ticker-wrap">
  <div class="ticker-label">BREAKING</div>
  <div class="ticker-track">
    <span id="ticker-text" class="ticker-text">
      UNCLE RANDY WATCHING NEWS &#9733; DAVE'S COUSIN RICKY CONFIRMS EVERYTHING &#9733; BOATS MAY BE INVOLVED &#9733; GOLD STILL REAL, PAPER STILL SUSPECT &#9733; BARBARA'S COOKING REMAINS UNDEFEATED &#9733; CERTIFICATES OF DEPOSIT CRIMINALLY UNDERRATED &#9733;
    </span>
  </div>
</div>

<!-- MASTHEAD -->
<div class="masthead">
  <div class="masthead-topbar">
    <span>EST. THIS WEEK &nbsp;&#9733;&nbsp; PARMA, OHIO</span>
    <span>OHIO'S LEAST RELIABLE SOURCE OF CURRENT EVENTS</span>
    <span class="masthead-price">25&cent;</span>
  </div>
  <div class="masthead-title">Uncle Randy's America</div>
  <div class="masthead-rule"></div>
  <div class="masthead-sub">&ldquo;I heard it from Dave. Dave heard it from Ricky. Ricky works near a building.&rdquo;</div>
  <div class="masthead-rule"></div>
  <div id="stats-bar" class="masthead-statsbar"
       hx-get="/api/state" hx-trigger="load, every 60s" hx-swap="innerHTML">
    Loading Randy's current status&hellip;
  </div>
</div>

<!-- FRONT PAGE -->
<div class="front-grid">

  <!-- LEFT: ASK RANDY -->
  <div class="col-left">
    <div class="section-rule">&#9733; Ask Uncle Randy &#9733;</div>
    <p class="ask-preamble">Randy answers your questions based entirely on what he believes, which is wrong. He will be confident about it.</p>
    <form id="ask-form">
      <input id="ask-input" class="ask-input" type="text"
             placeholder="Randy, what about the economy?" />
      <button class="ask-btn" type="submit">Submit Question</button>
      <span id="ask-spinner" class="ask-thinking">Randy is thinking&hellip;</span>
    </form>
    <div id="randy-answer" class="ask-answer"></div>
  </div>

  <!-- CENTER: TODAY'S BRIEFING -->
  <div class="col-mid">
    <div class="section-rule">&#9733; Today's Briefing &#9733;</div>
    <div id="today-feed"
         hx-get="/api/state" hx-trigger="load" hx-swap="innerHTML"
         hx-select="#today-feed-inner">
      <div id="today-feed-inner"
           style="font-style:italic;color:var(--ink-faded);font-size:12px;">
        Loading Randy's latest takes&hellip;
      </div>
    </div>
  </div>

  <!-- RIGHT: VITALS + INGEST -->
  <div class="col-right">
    <div class="section-rule">&#9733; Randy's Vitals &#9733;</div>
    <div class="vital-block">
      <div class="vital-num" id="v-day">&mdash;</div>
      <div class="vital-label">Days of Misinformation</div>
    </div>
    <div class="vital-block">
      <div class="vital-num" id="v-beliefs">&mdash;</div>
      <div class="vital-label">Wrong Beliefs Accumulated</div>
    </div>
    <div class="vital-block">
      <div class="vital-num" id="v-conspiracies">&mdash;</div>
      <div class="vital-label">Contradictions &ldquo;Reconciled&rdquo;</div>
    </div>
    <div id="v-last" class="vital-last"></div>

    <div style="margin-top:14px;border-top:1px solid var(--rule-lt);padding-top:10px;font-size:10px;color:var(--ink-faded);font-style:italic;line-height:1.5;">
      Randy reads the news every morning at 8&nbsp;AM. He&rsquo;s been doing it since Tuesday.
    </div>
  </div>

</div>

<!-- WORLDVIEW / CLASSIFIEDS -->
<div class="classifieds-head">
  <h2>&#9733; Randy's Worldview &#9733;</h2>
  <p>Everything he now believes. Built entirely from misheard news. Growing daily.</p>
</div>
<div id="worldview"
     hx-get="/api/worldview" hx-trigger="load" hx-swap="innerHTML">
  <div class="classifieds-grid">
    <div class="classified-item" style="font-style:italic;color:var(--ink-faded);">Querying the belief graph&hellip;</div>
  </div>
</div>

<!-- FOOTER -->
<div class="paper-footer">
  Uncle Randy's America runs on a Fly.io Sprite 24/7. Randy has no idea. &nbsp;&#9733;&nbsp;
  Powered by Anthropic &middot; Pinecone &middot; Box &middot; Fly.io Sprites
</div>

</div><!-- /page-wrap -->

<script>
function escHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// Live date in masthead
(function() {
  const d = new Date();
  const bar = document.querySelector('.masthead-topbar span');
  if (bar) bar.textContent =
    d.toLocaleDateString('en-US',{month:'long',day:'numeric',year:'numeric'}).toUpperCase() +
    '  ★  PARMA, OHIO';
})();

// Update ticker with real beliefs
function updateTicker(beliefs) {
  if (!beliefs || !beliefs.length) return;
  const items = beliefs.slice(0,20)
    .map(b => (b.belief||'').replace(/^Randy believes\s*/i,'').toUpperCase())
    .filter(Boolean);
  if (!items.length) return;
  document.getElementById('ticker-text').textContent = items.join(' ★ ') + ' ★ ';
}

// HTMX handlers
document.body.addEventListener('htmx:afterSwap', function(evt) {
  const path = evt.detail.requestConfig && evt.detail.requestConfig.path;
  if (path === '/api/state') {
    try { const d = JSON.parse(evt.detail.xhr.responseText); renderStats(d); renderFeed(d); } catch(e){}
  }
  if (path === '/api/worldview') {
    try { const d = JSON.parse(evt.detail.xhr.responseText); renderWorldview(d, evt.detail.target); updateTicker(d.beliefs); } catch(e){}
  }
});


// Ask Randy
document.getElementById('ask-form').addEventListener('submit', async function(e) {
  e.preventDefault();
  const q = document.getElementById('ask-input').value.trim();
  if (!q) return;
  const spinner = document.getElementById('ask-spinner');
  const ans = document.getElementById('randy-answer');
  spinner.style.display = 'block';
  ans.innerHTML = '';
  try {
    const r = await fetch('/api/ask', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({question: q})
    });
    const d = await r.json();
    if (!r.ok) {
      const msg = r.status === 429
        ? 'Randy can only take so many calls at once. Give him a few minutes.'
        : (d.detail || 'Randy is unavailable right now. Try again in a minute.');
      ans.innerHTML = '<em style="color:var(--red);font-size:11px;">' + escHtml(msg) + '</em>';
    } else {
      ans.innerHTML =
        '<span class="ask-meta">Based on ' + d.beliefs_used + ' things he believes</span>' +
        escHtml(d.answer);
    }
  } catch(err) {
    ans.innerHTML = '<em style="color:var(--red);font-size:11px;">Randy is unavailable right now. Try again in a minute.</em>';
  } finally {
    spinner.style.display = 'none';
  }
});

function renderStats(d) {
  const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
  set('v-day', d.day || 0);
  set('v-beliefs', d.total_beliefs || 0);
  set('v-conspiracies', d.total_conspiracies || 0);
  const last = document.getElementById('v-last');
  if (last && d.last_ingest)
    last.textContent = 'Last briefing: ' + new Date(d.last_ingest).toLocaleString();

  const bar = document.getElementById('stats-bar');
  if (bar) bar.innerHTML =
    'Day <strong>' + (d.day||0) + '</strong> &nbsp;★&nbsp; ' +
    '<strong>' + (d.total_beliefs||0) + '</strong> Wrong Beliefs &nbsp;★&nbsp; ' +
    '<strong>' + (d.total_conspiracies||0) + '</strong> Contradictions Reconciled &nbsp;★&nbsp; ' +
    'Last Briefing: ' + (d.last_ingest ? new Date(d.last_ingest).toLocaleString().toUpperCase() : 'NOT YET');
}

function renderFeed(d) {
  const el = document.getElementById('today-feed');
  if (!el) return;
  const history = d.history || [];
  if (!history.length) {
    el.innerHTML = '<p style="font-style:italic;color:var(--ink-faded);font-size:12px;">No briefings yet. Hit &ldquo;Run Ingest Now&rdquo; to start Randy\'s news day.</p>';
    return;
  }
  const today = history[0];
  let html = '<div style="font-size:9.5px;letter-spacing:1px;text-transform:uppercase;color:var(--ink-faded);margin-bottom:10px;">Day ' + today.day + ' &mdash; ' + escHtml(today.date) + '</div>';
  for (const e of today.entries) {
    html += '<div class="story-card">' +
      '<span class="story-stamp">Exclusive</span>' +
      '<div class="story-hed">' + escHtml(e.belief.replace(/^Randy believes\s*/i,'')) + '</div>' +
      '<div class="story-byline">By Dave &amp; Ricky &middot; As Told to Uncle Randy &middot; Unverified</div>' +
      '<div class="story-real">Real headline: ' + escHtml(e.headline) +
        (e.url && /^https?:\/\//i.test(e.url) ? ' <a href="' + escHtml(e.url) + '" target="_blank">[source]</a>' : '') +
      '</div>' +
      '<div class="story-randy">&ldquo;' + escHtml(e.randy) + '&rdquo;</div>' +
      (e.conspiracy
        ? '<div class="conspiracy-box"><span class="conspiracy-label">⚠ Contradiction Detected &mdash; Randy Reconciles</span>' + escHtml(e.conspiracy) + '</div>'
        : '') +
    '</div>';
  }
  el.innerHTML = html;
}

function renderWorldview(data, el) {
  const beliefs = data.beliefs || [];
  if (!beliefs.length) {
    el.innerHTML = '<div class="classifieds-grid"><div class="classified-item" style="font-style:italic;color:var(--ink-faded);">Randy hasn\'t formed any beliefs yet.</div></div>';
    return;
  }
  const regular     = beliefs.filter(b => !b.is_conspiracy);
  const conspiracies = beliefs.filter(b =>  b.is_conspiracy);

  let html = '<div class="classifieds-grid">';
  for (const b of regular) {
    html += '<div class="classified-item">' +
      '<span class="classified-pin">★</span> ' + escHtml(b.belief) +
      '<span class="classified-meta">Day ' + b.day + ' &middot; ' + escHtml((b.source||'').substring(0,45)) + '</span>' +
    '</div>';
  }
  html += '</div>';

  if (conspiracies.length) {
    html += '<div class="conspiracy-classifieds-head">🕳 Randy\'s Reconciliations (' + conspiracies.length + ')</div>' +
      '<div class="conspiracy-classifieds-grid">';
    for (const b of conspiracies) {
      html += '<div class="conspiracy-item">' +
        '🌀 ' + escHtml(b.belief) +
        '<span class="conspiracy-item-meta">Day ' + b.day + '</span>' +
      '</div>';
    }
    html += '</div>';
  }
  el.innerHTML = html;
}
</script>
</body>
</html>
"""
