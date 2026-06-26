import uvicorn
import os
from app.config import settings

if __name__ == "__main__":
    # Get the directory of this script (backend/)
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
        reload_dirs=[os.path.join(backend_dir, "app")]
    )

