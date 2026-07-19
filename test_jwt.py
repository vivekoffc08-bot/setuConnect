import sys
sys.path.append(".")
from config.settings import get_settings
import jwt
token = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJqdGkiOiIxZGY1ZTgxMS1hMDI1LTQxOWQtYjBmMC01NzJlYjE5ZGE2ODkiLCJleHAiOjE3ODQyNzA5MjEsInByb21wdCI6IllvdSBhcmUgRXZhLCBhIGhlbHBmdWwgY3VzdG9tZXIgc3VwcG9ydCBhZ2VudCBmb3IgU3RyYXRlZ2ljIEVSUC4iLCJhZ2VudF9pZCI6ImRlbW8tYWdlbnQtNlx1MjAxZCAgIC0td2ViaG9vayBodHRwczovL3N0cmF0ZWdpY2VycC5jZW50aWxvcXV5LmNvbS9ydW50aW1lL3dlYmhvb2svYThhYzA5MjYtZGE5OS00ZDA0LWIzOGEtNGUyOWYxZDQ0M2FkL3dlYmhvb2tUcmlnZ2VyLzgwN2E4YmZhLWRlYWEtNDZmYy1hNWU0LWUxNmQ2MTY5N2QwNyJ9.4nUVC7YOYvrlP8nZ38xDUCrSlu8hMslwMGcd-LN0auY"
settings = get_settings()
try:
    payload = jwt.decode(token, settings.demo.token_secret, algorithms=["HS256"])
    print("Payload:", payload)
except Exception as e:
    print("Exception:", e)
