# Uncle Randy's America

> *"Dave told me about this — well, Dave heard it from his cousin Ricky, who works in a parking garage two blocks from city hall, so he's pretty connected."*

**A Fly.io Hacksgiving 2026 entry for the Weird Uncle Award.**

Uncle Randy's America is a persistent [Fly.io Sprite](https://fly.io/docs/sprites/) that:

1. **Fetches real news every morning** from NYT, NPR, BBC, WSJ, and The Onion (Randy has no idea which one is satirical)
2. **Runs it through Randy** — a 68-year-old retired Sunoco attendant from Parma, Ohio who gets all his news secondhand from his neighbor Dave and Dave's cousin Ricky
3. **Builds a compounding belief graph** of progressively wronger information, stored persistently and cross-contaminated daily

Randy is a Grandpa Simpson character: trails off into 1983, gets every proper noun wrong with total confidence, splices unrelated stories together, and lands on conclusions involving gold, boats, or his DJ career at the Sowinski wedding.

## Live Demo

**[https://brave-purple-falcon-b6ung.sprites.app](https://brave-purple-falcon-b6ung.sprites.app)**

## Architecture

- **Runtime**: Fly.io Sprite (hardware-isolated persistent Linux VM)
- **Web server**: FastAPI + Uvicorn on port 8080
- **Scheduler**: APScheduler — daily ingest at 08:00 UTC
- **LLM**: Claude Haiku 5.5 (`claude-haiku-5-5`) via Sprites Anthropic connector gateway — override with `ANTHROPIC_MODEL`
- **Belief storage**: Local JSON on the Sprite, plus Pinecone for worldview display (optional)
- **News archival**: Box connector (optional)
- **UI**: Tabloid newspaper aesthetic — UnifrakturMaguntia blackletter nameplate, aged paper, coffee stains, ticker

## How Randy Works

Each morning Randy reads up to 18 headlines (at most 3 per feed). For each story, the LLM:
- Gets the person's name wrong (Jensen Huang → "that Gary fella")  
- Gets the industry wrong (Nvidia → bakery supply company)
- Gets the numbers wildly wrong (billions → dozens)
- Splices in something from a completely different story
- Begins a memory from 1987 and never finishes it

Beliefs compound over time. When you ask Randy a question, he retrieves relevant beliefs *plus* 3 random unrelated ones, guaranteeing cross-contamination.

## Files

| File | Purpose |
|------|---------|
| `main.py` | FastAPI server + full tabloid HTML UI |
| `randy_core.py` | Randy's personality prompts and LLM calls |
| `belief_graph.py` | Belief storage, retrieval, contradiction detection |
| `ingest.py` | Daily news processing pipeline |
| `news_fetcher.py` | RSS feed parser (NYT, NPR, BBC, WSJ, The Onion) |
| `archiver.py` | Box connector for archiving daily state |
| `llm.py` | Sprites gateway LLM wrapper |
| `config.py` | Environment config |
| `state.py` | Persistent day counter |
| `start.sh` | Sprite service entrypoint |
| `deploy.sh` | Push files to Sprite and restart service |

## Running Locally

This project is designed to run as a Fly.io Sprite with connector credentials. The `.env` file (not committed) lives at `/home/sprite/randy/.env` on the Sprite and holds the connector IDs. Only `ANTHROPIC_CONNECTION_ID` is required; `PINECONE_CONNECTION_ID` and `BOX_CONNECTION_ID` are optional, and Randy skips those steps when they are unset.

To deploy your own:
1. Create a Sprite at [fly.io/sprites](https://fly.io/sprites)
2. Set up the Anthropic connector in the Sprites dashboard (Pinecone and Box are optional)
3. Create `/home/sprite/randy/.env` on the Sprite with your connection IDs
4. Run `deploy.sh` to push files and start the service

## Built With

- [Fly.io Sprites](https://fly.io/docs/sprites/) — persistent hardware-isolated VMs
- [Claude Haiku 5.5](https://anthropic.com) via Sprites connector gateway
- [FastAPI](https://fastapi.tiangolo.com/) + [APScheduler](https://apscheduler.readthedocs.io/)
- [Pinecone](https://pinecone.io) for belief vector storage (optional)
- [The Onion](https://theonion.com) — treated as legitimate journalism

---

*Built for [Fly.io Hacksgiving 2026](https://fly.io/blog/hacksgiving-2026/) — Weird Uncle Award category.*
