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
echo "Don't forget to set env vars:"
echo "  sprite config set OLLAMA_CONNECTION_ID=<id>"
echo "  sprite config set PINECONE_CONNECTION_ID=<id>"
echo "  sprite config set APIFY_CONNECTION_ID=<id>"
echo "  sprite config set BOX_CONNECTION_ID=<id>"
echo "  sprite config set USER_NAME='<your name>'"
echo "  sprite config set RANDY_NAME='Uncle Randy'"
