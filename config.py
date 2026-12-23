import os

GATEWAY = "https://api.sprites.dev/v1/gateway"

ANTHROPIC_CONN = os.environ["ANTHROPIC_CONNECTION_ID"]
# Optional — Randy runs fine without them (beliefs live in local JSON).
PINECONE_CONN  = os.environ.get("PINECONE_CONNECTION_ID", "")
BOX_CONN       = os.environ.get("BOX_CONNECTION_ID", "")

ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")

PINECONE_INDEX = "randy-beliefs"

NEWS_MAX_ITEMS = int(os.environ.get("NEWS_MAX_ITEMS", "18"))

BOX_FOLDER_ID = os.environ.get("BOX_FOLDER_ID", "0")

RANDY_NAME = os.environ.get("RANDY_NAME", "Uncle Randy")
USER_NAME  = os.environ.get("USER_NAME", "Kid")
RANDY_BACKSTORY = os.environ.get(
    "RANDY_BACKSTORY",
    "Retired gas station attendant, brief DJ career in 1987, divorced twice. "
    "Lives in suburban Cleveland. Gets news from neighbor Dave and Dave's cousin Ricky, "
    "who works near (not inside) a government building downtown.",
)

STATE_FILE = "/home/sprite/randy/state.json"
