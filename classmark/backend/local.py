"""Run the real Lambda handler through a small local-only HTTP adapter."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).parent / "src"))


def configure():
    os.environ.setdefault("DYNAMODB_ENDPOINT", "http://127.0.0.1:8001")
    os.environ.setdefault("TABLE_NAME", "classmark-local")
    os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")
    os.environ.setdefault("AWS_ACCESS_KEY_ID", "local")
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "local")
    os.environ.setdefault("APP_SECRET", "classmark-local-only-never-use-in-aws")


class Request(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Keep request paths, headers and student details out of local logs.
        pass

    def handle_request(self):
        from app import handler

        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= 4096:
                self.send_error(413)
                return
            body = self.rfile.read(size).decode()
        except (ValueError, UnicodeError):
            self.send_error(400)
            return
        url = urlsplit(self.path)
        result = handler({
            "rawPath": url.path,
            "queryStringParameters": dict(parse_qsl(url.query)),
            "headers": dict(self.headers.items()),
            "requestContext": {"http": {"method": self.command, "sourceIp": self.client_address[0]}},
            "body": body,
        }, None)
        self.send_response(result["statusCode"])
        for name, value in result["headers"].items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(result["body"].encode())

    do_GET = do_POST = handle_request


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--port", type=int, default=8000)
    configure()
    port = args.parse_args().port
    print(f"Classmark API at http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Request).serve_forever()
