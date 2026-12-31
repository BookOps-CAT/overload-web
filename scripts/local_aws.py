"""Run a local AWS emulator for development.

Starts a moto server on http://127.0.0.1:5000, creates the AWS resources the
app expects, and runs until stopped with Ctrl+C. Everything is held in memory
and is lost when the server stops; restarting this script recreates it.

Usage:
    uv run python scripts/local_aws.py
"""

from __future__ import annotations

import os
import time

import boto3
from dotenv import load_dotenv
from moto.server import ThreadedMotoServer

HOST = "127.0.0.1"
PORT = 5000


def create_resources(endpoint_url: str) -> None:
    """Create the resources the app needs. Add new AWS resources here."""
    session = boto3.Session(
        aws_access_key_id="test", aws_secret_access_key="test", region_name="us-east-1"
    )
    s3 = session.client("s3", endpoint_url=endpoint_url)
    bucket = os.environ.get("S3_BUCKET", "overload-dev")
    s3.create_bucket(Bucket=bucket)
    print(f"Created S3 bucket: {bucket}")


def main() -> None:
    """Start the moto server, create resources, and wait for Ctrl+C."""
    load_dotenv(dotenv_path=".env")
    server = ThreadedMotoServer(ip_address=HOST, port=PORT)
    server.start()
    endpoint_url = f"http://{HOST}:{PORT}"
    print(f"Local AWS running at {endpoint_url} (Ctrl+C to stop)")
    try:
        create_resources(endpoint_url)
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        print("Local AWS stopped.")


if __name__ == "__main__":
    main()
