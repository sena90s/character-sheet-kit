"""Serve Character Sheet Kit and proxy requests to a local ComfyUI server."""

import base64
import binascii
import http.client
import json
import mimetypes
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
ORIGIN = "http://127.0.0.1:8765"
FILES = {"index.html", "app.js", "generation.js", "sample.js", "style.css", "zip.js"}
TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
JOB = re.compile(r"/api/comfy/jobs/([0-9a-fA-F-]{36})(?:/([0-9]{1,2}))?")
MAX_IMAGE = 16 * 1024 * 1024
MAX_JSON = 24 * 1024 * 1024


class InvalidWorkflow(ValueError):
    pass


def request_comfy(method, path, body=None, headers=None, limit=4 * 1024 * 1024):
    connection = http.client.HTTPConnection("127.0.0.1", 8188, timeout=12)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("ComfyUI response too large")
        return response.status, data
    finally:
        connection.close()


def send_workflow(payload):
    graph = payload["graph"]
    if not isinstance(graph, dict) or len(graph) > 500:
        raise InvalidWorkflow("Expected an API workflow")
    image_node = graph[payload["imageNode"]]
    text_node = graph[payload["textNode"]]
    if (image_node.get("class_type") != "LoadImage"
            or not isinstance(image_node["inputs"]["image"], str)
            or not isinstance(text_node["inputs"]["text"], str)):
        raise InvalidWorkflow("Choose a LoadImage node and a node with an editable text input")
    extension = payload["extension"]
    reference = payload["reference"]
    instruction = payload["prompt"]
    if extension not in TYPES or not isinstance(instruction, str) or not 1 <= len(instruction) <= 2000:
        raise InvalidWorkflow("Invalid reference or instruction")
    prefix, _, encoded = reference.partition(",")
    if prefix not in {"data:;base64", "data:application/octet-stream;base64", f"data:{TYPES[extension]};base64"}:
        raise InvalidWorkflow("Unexpected image type")
    image = base64.b64decode(encoded, validate=True)
    valid_signature = {
        "png": image.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpg": image.startswith(b"\xff\xd8\xff"),
        "webp": image.startswith(b"RIFF") and image[8:12] == b"WEBP",
    }
    if not valid_signature[extension] or len(image) > MAX_IMAGE:
        raise InvalidWorkflow("Unexpected image bytes")

    boundary = uuid.uuid4().hex
    filename = f"sheet-kit-{boundary}.{extension}"
    multipart = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {TYPES[extension]}\r\n\r\n"
    ).encode() + image + f"\r\n--{boundary}--\r\n".encode()
    status, body = request_comfy(
        "POST", "/upload/image", multipart,
        {"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    if status >= 300:
        return 400, {"error": "image_rejected"}
    uploaded = json.loads(body)
    if uploaded.get("name") != filename or uploaded.get("subfolder") or uploaded.get("type") != "input":
        raise ValueError("Unexpected upload response")
    image_node["inputs"]["image"] = filename
    text_node["inputs"]["text"] = instruction
    status, body = request_comfy(
        "POST", "/prompt", json.dumps({"prompt": graph}).encode(),
        {"Content-Type": "application/json"},
    )
    if 400 <= status < 500:
        return 400, {"error": "workflow_rejected"}
    if status != 200:
        return 502, {"error": "unknown"}
    job_id = json.loads(body).get("prompt_id", "")
    if not JOB.fullmatch(f"/api/comfy/jobs/{job_id}"):
        return 502, {"error": "unknown"}
    return 200, {"id": job_id}


def outputs(job_id):
    status, body = request_comfy("GET", f"/history/{job_id}")
    if status != 200:
        raise ValueError("History unavailable")
    job = json.loads(body).get(job_id)
    if not job:
        return "pending", []
    if job.get("status", {}).get("status_str") == "error":
        return "failed", []
    images = []
    for node in job.get("outputs", {}).values():
        for item in node.get("images", []):
            name = item.get("filename", "")
            extension = Path(name).suffix.lower().lstrip(".")
            if extension == "jpeg":
                extension = "jpg"
            if extension in TYPES and item.get("type") in {"output", "temp"}:
                images.append((extension, {key: item.get(key, "") for key in ("filename", "subfolder", "type")}))
    return "completed", images[:20]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def reply(self, status, data, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def json_reply(self, status, value):
        self.reply(status, json.dumps(value).encode(), "application/json")

    def do_POST(self):
        if (self.path != "/api/comfy/jobs" or self.headers.get("Host") != "127.0.0.1:8765"
                or self.headers.get("Origin") != ORIGIN
                or self.headers.get_content_type() != "application/json"):
            self.json_reply(403, {"error": "forbidden"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_JSON:
                raise ValueError("Request too large")
            payload = json.loads(self.rfile.read(length))
        except (ValueError, TypeError):
            self.json_reply(400, {"error": "invalid_request"})
            return
        try:
            status, result = send_workflow(payload)
        except ConnectionRefusedError:
            status, result = 502, {"error": "unreachable"}
        except (InvalidWorkflow, KeyError, AttributeError, TypeError, binascii.Error):
            status, result = 400, {"error": "invalid_workflow"}
        except (OSError, http.client.HTTPException, ValueError):
            status, result = 502, {"error": "unknown"}
        self.json_reply(status, result)

    def do_GET(self):
        if self.headers.get("Host") != "127.0.0.1:8765":
            self.json_reply(403, {"error": "forbidden"})
            return
        filename = self.path.removeprefix("/") or "index.html"
        if filename in FILES:
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            self.reply(200, (ROOT / filename).read_bytes(), f"{content_type}; charset=utf-8")
            return
        match = JOB.fullmatch(self.path)
        if not match:
            self.json_reply(404, {"error": "not_found"})
            return
        job_id, index = match.groups()
        try:
            state, images = outputs(job_id)
            if index is None:
                self.json_reply(200, {"state": state, "images": [ext for ext, _ in images]})
                return
            if int(index) >= len(images):
                self.json_reply(404, {"error": "not_found"})
                return
            extension, query = images[int(index)]
            status, data = request_comfy("GET", "/view?" + urlencode(query), limit=MAX_IMAGE)
            if status == 200:
                self.reply(200, data, TYPES[extension])
            else:
                self.json_reply(502, {"error": "image_unavailable"})
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
            self.json_reply(502, {"error": "history_unavailable"})


if __name__ == "__main__":
    print(f"Open {ORIGIN} in Chrome or Edge. Press Ctrl+C to stop.")
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
