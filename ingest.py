"""
The pipeline: real news → Randy's corrupted version → belief graph.
Called once per day by the scheduler in main.py.
"""
import logging
from datetime import datetime, timezone

import news_fetcher
import randy_core
import belief_graph
import archiver
from state import load_state, save_state

log = logging.getLogger(__name__)

# Topics Randy should never touch — too sensitive, too dark, or too likely
# to generate harmful output even when played for laughs.
_SKIP_KEYWORDS = frozenset([
    # Middle East conflict
    "israel", "israeli", "palestine", "palestinian", "gaza", "west bank",
    "hamas", "hezbollah", "idf", "netanyahu",
    # Holocaust / World War II / antisemitism — too risky even indirectly
    "holocaust", "auschwitz", "antisemit", "world war ii", "world war 2",
    " wwii", "ww2", "nazi", "nazis",
    # Hate crimes
    "hate crime",
    # Sexual violence / child abuse
    "rape", "rapist", "sexual assault", "child abuse", "sex trafficking",
    "pedophile", "pedophilia",
    # Genocide / ethnic cleansing
    "genocide", "ethnic cleansing",
    # Cultural heritage and historical oppression — telephone game can mangle these offensively
    "slavery", "enslaved", "plantation",
    "civil rights", "segregation", "jim crow", "reconstruction era",
    "reparations", "colonialism", "colonial era",
    "indigenous rights", "tribal sovereignty",
    # Mass shootings / terrorism
    "mass shooting", "school shooting", "terrorist attack", "suicide bomber",
])


def _should_skip(story: dict) -> bool:
    text = (story.get("title", "") + " " + story.get("description", "")).lower()
    return any(kw in text for kw in _SKIP_KEYWORDS)


def run_daily_ingest() -> dict:
    state = load_state()
    day = state["day"] + 1
    log.info("Starting daily ingest — Day %d", day)

    stories = news_fetcher.fetch_top_news()
    log.info("Fetched %d stories", len(stories))

    entries = []
    for story in stories:
        if _should_skip(story):
            log.info("Skipping sensitive story: %s", story["title"][:60])
            continue
        try:
            existing = belief_graph.get_relevant_beliefs(story["title"], top_k=4)
            result = randy_core.corrupt_news(story["title"], story["description"], existing)

            contradictions = belief_graph.find_contradictions(result["belief"])
            is_conspiracy = False
            if contradictions:
                conspiracy = randy_core.reconcile_contradiction(
                    result["belief"], contradictions[0]["belief"]
                )
                log.info("Contradiction found — Randy reconciles with conspiracy")
                result["conspiracy"] = conspiracy
                belief_graph.store_belief(conspiracy, story["title"], day, is_conspiracy=True)
                is_conspiracy = True

            belief_graph.store_belief(result["belief"], story["title"], day, is_conspiracy)

            entries.append({
                "headline": story["title"],
                "source": story["source"],
                "url": story["url"],
                "randy": result["rant"],
                "belief": result["belief"],
                "conspiracy": result.get("conspiracy"),
            })
            log.info("Processed: %s", story["title"][:60])

        except Exception:
            log.exception("Failed to process story: %s", story["title"])

    try:
        if archiver.archive_day(day, entries):
            log.info("Archived Day %d to Box", day)
        else:
            log.info("Box not configured — skipping archive")
    except Exception:
        log.exception("Box archive failed — continuing anyway")

    state["day"] = day
    state["total_beliefs"] = state.get("total_beliefs", 0) + len(entries)
    state["total_conspiracies"] = state.get("total_conspiracies", 0) + sum(
        1 for e in entries if e.get("conspiracy")
    )
    state["last_ingest"] = datetime.now(timezone.utc).isoformat()
    state.setdefault("history", []).insert(0, {
        "day": day,
        "date": datetime.now(timezone.utc).strftime("%B %d, %Y"),
        "entries": entries,
    })
    state["history"] = state["history"][:30]
    save_state(state)

    log.info("Day %d complete — %d stories processed", day, len(entries))
    return {"day": day, "stories": len(entries)}
