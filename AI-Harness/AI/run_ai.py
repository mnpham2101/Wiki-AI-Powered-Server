import uvicorn
from ai_service.config import get_settings

if __name__ == "__main__":
    uvicorn.run(
        "ai_service.api.app:app", 
        host="127.0.0.1", 
        port=get_settings().port, 
        reload=True)