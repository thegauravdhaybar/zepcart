from .base import *  # noqa: F401, F403

DEBUG = True
if "testserver" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("testserver")
