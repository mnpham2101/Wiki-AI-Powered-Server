import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

if __name__ == "__main__":
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)
    port = int(os.environ.get("PORT", 8001))
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, reload=False)
