"""Constants of the Mnemosyneum conversation agent: integration domain and the
Ask API endpoints (scripts/rag/api_server.py, reached via localhost because
Home Assistant runs with network_mode host)."""
DOMAIN = "mnemosyneum_conversation"
ASK_API_URL = "http://localhost:5060/v1/ask"
ASK_API_STREAM_URL = "http://localhost:5060/v1/ask/stream"
API_KEY_FILE = "/config/mnemosyneum_api_key.secret"
