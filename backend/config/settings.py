from pathlib import Path
from dotenv import load_dotenv
import os

# Load .env from project root
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

FINEDGE_API_KEY = os.getenv("FINEDGE_API_KEY")
MARKETAUX_API_KEY = os.getenv("MARKETAUX_API_KEY")

FINEDGE_BASE_URL = "https://data.finedgeapi.com/api/v1"
MARKETAUX_BASE_URL = "https://api.marketaux.com/v1"
REQUEST_TIMEOUT = 30

# PostgreSQL Configuration
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")