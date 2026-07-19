"""
Test webhook service signing logic.
"""

import json

from agent.services.webhook import WebhookService
from config.settings import Settings


def test_webhook_signing():
    settings = Settings()
    settings.webhook.secret = "test_secret"
    
    service = WebhookService(settings)
    
    payload = {"test": "data"}
    payload_bytes = json.dumps(payload).encode("utf-8")
    
    signature = service._sign_payload(payload_bytes)
    
    # Expected HMAC-SHA256 of '{"test": "data"}' with key 'test_secret'
    # b74681f21eb7984f479d201a08daecaf5242f360c7a5225d3cc5bd15d4fc7e31
    assert signature == "b74681f21eb7984f479d201a08daecaf5242f360c7a5225d3cc5bd15d4fc7e31"
