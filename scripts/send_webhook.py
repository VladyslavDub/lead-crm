"""Send a signed test lead to the webhook, like an external website form would.

    python scripts/send_webhook.py --url http://localhost:8000 --secret local-docker-webhook-secret
    python scripts/send_webhook.py ... --email jane@example.com   # run twice -> second is a duplicate
    python scripts/send_webhook.py ... --key fixed-key-1          # run twice -> idempotent replay

Only the standard library is used, so it runs anywhere with Python 3.10+.
"""

import argparse
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL of the CRM")
    parser.add_argument("--secret", required=True, help="WEBHOOK_SECRET of the server")
    parser.add_argument("--name", default="Jamie Fictional")
    parser.add_argument("--email", default=f"jamie.{uuid.uuid4().hex[:6]}@example.com")
    parser.add_argument("--company", default="Example Ltd")
    parser.add_argument("--message", default="Sent by scripts/send_webhook.py")
    parser.add_argument("--key", default=None, help="Idempotency-Key (random by default)")
    args = parser.parse_args()

    body = json.dumps(
        {"name": args.name, "email": args.email, "company": args.company, "message": args.message, "source": "website"}
    ).encode()
    timestamp = str(int(time.time()))
    signature = "sha256=" + hmac.new(args.secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        args.url.rstrip("/") + "/api/webhooks/leads/",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Timestamp": timestamp,
            "X-Webhook-Signature": signature,
            "Idempotency-Key": args.key or str(uuid.uuid4()),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            replayed = response.headers.get("Idempotent-Replayed")
            print(response.status, response.read().decode(), "(replayed)" if replayed else "")
    except urllib.error.HTTPError as error:
        print(error.code, error.read().decode())


if __name__ == "__main__":
    main()
