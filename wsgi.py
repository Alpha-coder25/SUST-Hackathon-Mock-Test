"""
WSGI entry point for PythonAnywhere deployment.

Bridges the FastAPI (ASGI) app to WSGI using a2wsgi so that
PythonAnywhere's WSGI-based infrastructure can serve it.
"""

import os
import sys

# Add the project root to the Python path
path = os.path.dirname(os.path.abspath(__file__))
if path not in sys.path:
    sys.path.insert(0, path)

# Load .env file if present
dotenv_path = os.path.join(path, ".env")
if os.path.isfile(dotenv_path):
    with open(dotenv_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())

# Import the FastAPI app and wrap it with a2wsgi
from a2wsgi import ASGIMiddleware
from app.main import app

application = ASGIMiddleware(app)
