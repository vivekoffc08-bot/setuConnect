#!/usr/bin/env python3
"""
Generate a secure, single-use demo link for the VoiceAI platform.
This script creates a JWT containing the system prompt and agent ID,
which can be safely sent to a user.

Usage:
  python3 tools/generate_demo_link.py --prompt "You are a helpful assistant" --agent-id 123
"""

import argparse
import datetime
import uuid
import jwt
from pathlib import Path
import sys

# Add parent dir to path so we can import config
sys.path.append(str(Path(__file__).parent.parent))

from config.settings import get_settings

def generate_link(prompt: str, agent_id: str, webhook_url: str = None) -> str:
    settings = get_settings()
    secret = settings.demo.token_secret
    
    if not secret:
        print("Error: DEMO_TOKEN_SECRET not configured in .env", file=sys.stderr)
        sys.exit(1)
        
    jti = str(uuid.uuid4())
    expiry = datetime.datetime.utcnow() + datetime.timedelta(minutes=settings.demo.token_expiry_minutes)
    
    payload = {
        "jti": jti,
        "exp": expiry,
        "prompt": prompt,
        "agent_id": agent_id,
    }
    if webhook_url:
        payload["webhook_url"] = webhook_url
        
    token = jwt.encode(payload, secret, algorithm="HS256")
    
    # We assume the frontend has a /demo endpoint that accepts ?t=<token>
    base_url = settings.demo.base_url.rstrip("/")
    demo_url = f"{base_url}/demo.html?t={token}"
    
    return demo_url

def main():
    parser = argparse.ArgumentParser(description="Generate a secure demo link for VoiceAI")
    parser.add_argument("--prompt", required=True, help="System prompt for the agent")
    parser.add_argument("--agent-id", default="demo-agent", help="Agent ID for tracking")
    parser.add_argument("--webhook", help="Optional webhook URL for post-call delivery")
    
    args = parser.parse_args()
    
    url = generate_link(args.prompt, args.agent_id, args.webhook)
    
    print("\n✅ Demo link generated successfully!\n")
    print(f"🔗 URL: {url}\n")
    print(f"⏰ Expires in: {get_settings().demo.token_expiry_minutes} minutes")
    print("🔒 Note: This link is strictly single-use.")

if __name__ == "__main__":
    main()
