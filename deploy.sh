#!/bin/bash
# Run this locally to push Randy to the Sprite and start him as a service.
set -e

SPRITE=brave-purple-falcon

echo "→ Uploading Randy to the Sprite..."
for f in config.py llm.py randy_core.py news_fetcher.py belief_graph.py archiver.py state.py ingest.py main.py requirements.txt start.sh; do
  sprite exec -- mkdir -p /home/sprite/randy
  cat "$f" | sprite exec --stdin -- tee "/home/sprite/randy/$f" > /dev/null
  echo "  ✓ $f"
done

echo "→ Making start.sh executable..."
sprite exec -- chmod +x /home/sprite/randy/start.sh

echo "→ Installing Python deps on Sprite..."
sprite exec -- bash -c "cd /home/sprite/randy && pip install -q -r requirements.txt"

echo "→ Creating Randy as a persistent service..."
sprite exec -- sprite-env services create randy \
  --command "bash /home/sprite/randy/start.sh" \
  --port 8080

echo "→ Starting the service..."
sprite exec -- sprite-env services restart randy

echo ""
echo "✓ Randy is live at: https://brave-purple-falcon-b6ung.sprites.app"
echo ""
echo "start.sh reads env vars from /home/sprite/randy/.env on the Sprite:"
echo "  ANTHROPIC_CONNECTION_ID=<id>        (required)"
echo "  ANTHROPIC_MODEL=claude-haiku-5-5    (optional — this is the default)"
echo "  PINECONE_CONNECTION_ID=<id>         (optional — beliefs stay in local JSON without it)"
echo "  BOX_CONNECTION_ID=<id>              (optional — daily archive is skipped without it)"
echo "  USER_NAME='<your name>'             (optional)"
echo "  RANDY_NAME='Uncle Randy'            (optional)"
