#!/usr/bin/env python3
"""Okkasari mee computer lo run cheyyandi — YouTube upload kosam refresh token istundi.

  pip install google-auth-oauthlib
  python get_refresh_token.py client_secret.json

Browser open avutundi; mee YouTube channel unna Google account tho login ayyi Allow nokkandi.
Print ayina YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN ni GitHub Secrets lo pettandi.
Ee values ni evvariki share cheyyakandi, chat lo kooda paste cheyyakandi.
"""
import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

path = sys.argv[1] if len(sys.argv) > 1 else "client_secret.json"
flow = InstalledAppFlow.from_client_secrets_file(path, SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
info = json.load(open(path))
info = info.get("installed") or info.get("web")
print("\nGitHub Secrets lo ivi add cheyyandi:\n")
print("YT_CLIENT_ID      =", info["client_id"])
print("YT_CLIENT_SECRET  =", info["client_secret"])
print("YT_REFRESH_TOKEN  =", creds.refresh_token)
