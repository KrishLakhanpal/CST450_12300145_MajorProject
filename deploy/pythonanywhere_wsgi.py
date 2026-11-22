# WSGI file for PythonAnywhere.
# Copy everything below into the WSGI configuration file linked on the PythonAnywhere "Web" tab,
# and replace USERNAME with your PythonAnywhere username.
import os
import sys

PROJECT = "/home/USERNAME/dav-placement-portal"
if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)

os.environ["BEHIND_PROXY"] = "1"    # PythonAnywhere serves the site over HTTPS through a proxy
os.environ["SECURE_COOKIES"] = "1"  # login cookies are only sent over HTTPS

from run import app as application  # noqa: E402,F401
