"""Importing this lets urllib calls from these scripts through the backend's sign-in lock (see auth_api.py)."""

import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from auth_api import load_secrets  # noqa: E402

_opener = urllib.request.build_opener()
_opener.addheaders = [("X-API-Key", load_secrets()["api_key"])]
urllib.request.install_opener(_opener)
