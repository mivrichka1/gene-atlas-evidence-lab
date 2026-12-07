import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
RUNTIME = Path(os.getenv('ATLAS_DATA_DIR', ROOT / 'runtime'))
RUNTIME.mkdir(parents=True, exist_ok=True)
MODEL = os.getenv('ROUTERAI_MODEL', 'deepseek/deepseek-v4-flash')
