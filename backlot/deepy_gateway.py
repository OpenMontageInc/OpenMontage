"""Authenticated, tenant-scoped access to the Deepy service on the active Pod.

The Pod exposes one in-process DeepyService. This gateway serializes session
switches and binds each Backlot owner to a dedicated saved Deepy session before
submitting a prompt. The browser never receives the RunPod URL or credentials.
"""

from __future__ import annotations

import http.cookiejar
import json
import mimetypes
import os
import re
import threading
import tempfile
import time
import uuid
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

from backlot import gpu_sessions

_POD_ID_RE = re.compile(r"^[A-Za-z0-9-]{1,100}$")
_SESSION_ID_RE = re.compile(r"^\d{8}-\d{6}-[a-f0-9]{8}$")
_MEDIA_ID_RE = re.compile(r"^(?:visual|audio):[a-f0-9]{12}$", re.IGNORECASE)
_MEDIA_REFERENCE_RE = re.compile(r"(?:visual|audio):[a-f0-9]{12}", re.IGNORECASE)
_GATEWAY_LOCK = threading.RLock()
_CLIENTS: dict[str, "_DeepyClient"] = {}


class _CsrfParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.value = ""

    def handle_starttag(self, tag: str, attrs) -> None:
        values = dict(attrs)
        if tag.lower() == "input" and values.get("name") == "csrf":
            self.value = str(values.get("value") or "")


class DeepyGatewayError(RuntimeError):
    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.status_code = status_code


class _DeepyClient:
    def __init__(self, pod_id: str, password: str):
        if not _POD_ID_RE.fullmatch(pod_id):
            raise DeepyGatewayError("Pod GPU hiện tại không hợp lệ.")
        if not password:
            raise DeepyGatewayError("Deepy chưa được cấu hình xác thực ở Backlot.")
        self.base = f"https://{pod_id}-7862.proxy.runpod.net"
        self.password = password
        self.jar = http.cookiejar.CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.jar))

    def _request(self, path: str, method: str = "GET", body: dict | None = None,
                 timeout: float = 30, expected: tuple[int, ...] = (200,),
                 auth_retried: bool = False):
        if not path.startswith("/") or ".." in path:
            raise DeepyGatewayError("Đường dẫn Deepy không hợp lệ.", 400)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        request = Request(
            self.base + path,
            data=data,
            method=method,
            headers={
                "Accept": "application/json, text/html",
                **({"Content-Type": "application/json"} if data is not None else {}),
            },
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                if response.status not in expected:
                    raise DeepyGatewayError(f"Deepy trả HTTP {response.status}.")
                return response.status, response.headers, response.read(32 * 1024 * 1024 + 1)
        except HTTPError as exc:
            if exc.code == 401:
                if auth_retried:
                    raise DeepyGatewayError("Xác thực Deepy thất bại; quản trị viên cần kiểm tra secret.") from None
                self._login()
                return self._request(path, method, body, timeout, expected, auth_retried=True)
            if exc.code in {409, 423}:
                raise DeepyGatewayError("Deepy đang xử lý yêu cầu khác; chờ một lát rồi thử lại.", 409) from None
            if exc.code in {400, 404}:
                raise DeepyGatewayError("Deepy từ chối yêu cầu; tải lại phiên và thử lại.", 400) from None
            raise DeepyGatewayError(f"Deepy hiện chưa sẵn sàng (HTTP {exc.code}).") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise DeepyGatewayError(f"Không kết nối được Deepy ({type(exc).__name__}).") from None

    def _login(self) -> None:
        login_url = self.base + "/auth/login?next=%2Fdeepy_api%2Fstate"
        try:
            with self.opener.open(Request(login_url, headers={"Accept": "text/html"}), timeout=20) as response:
                page = response.read(256 * 1024).decode("utf-8", errors="replace")
            parser = _CsrfParser()
            parser.feed(page)
            if not parser.value:
                raise DeepyGatewayError("Deepy chưa trả form đăng nhập hợp lệ.")
            request = Request(
                self.base + "/auth/login?next=%2Fdeepy_api%2Fstate",
                data=urlencode({"csrf": parser.value, "password": self.password}).encode("utf-8"),
                headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                method="POST",
            )
            with self.opener.open(request, timeout=20) as response:
                if response.status not in {200, 303}:
                    raise DeepyGatewayError("Không đăng nhập được vào Deepy.")
                response.read(1024)
        except HTTPError as exc:
            if exc.code in {401, 429}:
                raise DeepyGatewayError("Xác thực Deepy thất bại; quản trị viên cần kiểm tra secret.") from None
            raise DeepyGatewayError(f"Deepy đăng nhập lỗi HTTP {exc.code}.") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise DeepyGatewayError(f"Không kết nối được cổng đăng nhập Deepy ({type(exc).__name__}).") from None

    def request_json(self, path: str, method: str = "GET", body: dict | None = None,
                     timeout: float = 30, expected: tuple[int, ...] = (200,),
                     auth_retried: bool = False) -> dict:
        status, headers, raw = self._request(path, method, body, timeout, expected)
        if len(raw) > 32 * 1024 * 1024:
            raise DeepyGatewayError("Deepy trả dữ liệu vượt giới hạn.")
        if not raw:
            return {}
        content_type = str(headers.get("Content-Type", ""))
        if "json" not in content_type.lower():
            if "html" in content_type.lower() and not auth_retried:
                self._login()
                return self.request_json(path, method, body, timeout, expected, auth_retried=True)
            raise DeepyGatewayError("Deepy chưa hoàn tất đăng nhập.")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise DeepyGatewayError("Deepy trả dữ liệu không hợp lệ.") from None
        if not isinstance(data, dict):
            raise DeepyGatewayError("Deepy trả dữ liệu không hợp lệ.")
        return data

    def state(self) -> dict:
        return self.request_json("/deepy_api/state")


def _chat_payload(state: dict) -> dict:
    value = state.get("chat")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = {}
    return value if isinstance(value, dict) else {}


def _client(pod_id: str) -> _DeepyClient:
    password = os.environ.get("WANGP_AUTH_PASSWORD", "").strip()
    client = _CLIENTS.get(pod_id)
    if client is None or client.password != password:
        client = _DeepyClient(pod_id, password)
        _CLIENTS.clear()
        _CLIENTS[pod_id] = client
    return client


def _select_owner_session(client: _DeepyClient, pod_id: str, owner_id: str) -> tuple[str, dict]:
    state = client.state()
    if state.get("multi_session") is not True:
        raise DeepyGatewayError("Deepy chưa bật phiên riêng cho từng khách; chưa nhận tin nhắn để tránh lẫn dữ liệu.")
    if state.get("busy"):
        raise DeepyGatewayError("GPU Deepy đang xử lý phiên khác; đợi một lát rồi thử lại.", 409)
    session_id = gpu_sessions.get_deepy_session(pod_id, owner_id)
    active_id = str(state.get("active_session_id") or "")
    if session_id and not _SESSION_ID_RE.fullmatch(session_id):
        raise DeepyGatewayError("Mapping phiên Deepy hỏng; không thể tiếp tục phiên này.")
    if not session_id:
        state = client.request_json("/deepy_api/control", "POST", {"action": "reset", "payload": {}})
        session_id = str(state.get("active_session_id") or "")
        if not _SESSION_ID_RE.fullmatch(session_id):
            raise DeepyGatewayError("Deepy chưa tạo được phiên riêng cho tài khoản.")
        gpu_sessions.set_deepy_session(pod_id, owner_id, session_id)
    elif active_id != session_id:
        client.request_json("/deepy_api/control", "POST", {"action": "resume", "payload": {"id": session_id}})
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            state = client.state()
            restoration = state.get("restoration") if isinstance(state.get("restoration"), dict) else {}
            if state.get("active_session_id") == session_id and not restoration.get("pending"):
                break
            time.sleep(0.5)
        restoration = state.get("restoration") if isinstance(state.get("restoration"), dict) else {}
        if state.get("active_session_id") != session_id or restoration.get("pending"):
            raise DeepyGatewayError("Deepy chưa tải xong phiên riêng; thử lại sau.", 409)
    state = client.state()
    if state.get("active_session_id") != session_id or state.get("busy"):
        raise DeepyGatewayError("GPU Deepy đang bận hoặc phiên đã đổi; thử lại sau.", 409)
    return session_id, state


def _recent_media_ids(messages: list) -> list[str]:
    raw = json.dumps(messages, ensure_ascii=False)
    return sorted(set(_MEDIA_REFERENCE_RE.findall(raw)))[:100]


def history_for_owner(pod_id: str, owner_id: str) -> dict:
    """Select the owner's isolated Deepy chat and return its recent transcript."""
    with _GATEWAY_LOCK:
        client = _client(pod_id)
        session_id, state = _select_owner_session(client, pod_id, owner_id)
        messages = _chat_payload(state).get("messages", [])
        messages = messages[-40:] if isinstance(messages, list) else []
        return {"session_id": session_id, "messages": messages,
                "media_ids": _recent_media_ids(messages),
                "deepy_type": str(state.get("deepy_type") or ""), "multi_session": True}


def download_for_owner(pod_id: str, owner_id: str, media_id: str) -> tuple[str, str, str]:
    """Copy an owner-visible Deepy gallery file to a private temporary path."""
    if not _MEDIA_ID_RE.fullmatch(media_id):
        raise DeepyGatewayError("Media ID không hợp lệ.", 400)
    with _GATEWAY_LOCK:
        client = _client(pod_id)
        session_id, _state = _select_owner_session(client, pod_id, owner_id)
        path = f"/deepy_api/media/{quote(media_id, safe='')}/file"
        request = Request(client.base + path, headers={"Accept": "application/octet-stream"})
        directory = os.path.join(tempfile.gettempdir(), "openmontage-deepy-proxy")
        os.makedirs(directory, mode=0o700, exist_ok=True)
        os.chmod(directory, 0o700)
        fd, target = tempfile.mkstemp(prefix="media-", dir=directory)
        total = 0
        try:
            with os.fdopen(fd, "wb") as output:
                for auth_attempt in range(2):
                    try:
                        response_context = client.opener.open(request, timeout=60)
                    except HTTPError as exc:
                        if exc.code == 401 and auth_attempt == 0:
                            client._login()
                            continue
                        raise
                    with response_context as response:
                        media_type = response.headers.get_content_type()
                        if media_type == "text/html":
                            if auth_attempt == 0:
                                client._login()
                                continue
                            raise DeepyGatewayError("Deepy chưa hoàn tất đăng nhập.")
                        while True:
                            chunk = response.read(1024 * 1024)
                            if not chunk:
                                break
                            total += len(chunk)
                            if total > 512 * 1024 * 1024:
                                raise DeepyGatewayError("Media vượt giới hạn tải xuống 512 MiB.", 413)
                            output.write(chunk)
                    break
            if not total:
                raise DeepyGatewayError("Media Deepy rỗng.", 404)
            extension = mimetypes.guess_extension(media_type) or ".bin"
            return target, media_type, media_id.replace(":", "-") + extension
        except HTTPError as exc:
            try: os.unlink(target)
            except OSError: pass
            if exc.code == 404:
                raise DeepyGatewayError("Không tìm thấy media trong phiên Deepy này.", 404) from None
            if exc.code == 401:
                raise DeepyGatewayError("Phiên đăng nhập Deepy hết hạn; tải lại GPU Cloud rồi thử lại.") from None
            raise DeepyGatewayError(f"Deepy không thể tải media (HTTP {exc.code}).") from None
        except Exception:
            try: os.unlink(target)
            except OSError: pass
            raise


def chat_for_owner(pod_id: str, owner_id: str, text: str, *, timeout_seconds: int = 900) -> dict:
    """Send one chat turn on the owner's dedicated Deepy session and await completion."""
    message = str(text or "").strip()
    if not message or len(message) > 8000:
        raise DeepyGatewayError("Tin nhắn cần có nội dung và tối đa 8000 ký tự.", 400)
    with _GATEWAY_LOCK:
        client = _client(pod_id)
        state = client.state()
        if state.get("multi_session") is not True:
            raise DeepyGatewayError("Deepy chưa bật phiên riêng cho từng khách; chưa nhận tin nhắn để tránh lẫn dữ liệu.")
        if state.get("busy"):
            raise DeepyGatewayError("GPU Deepy đang bận; đợi job hiện tại xong rồi gửi lại.", 409)

        saved_id = gpu_sessions.get_deepy_session(pod_id, owner_id)
        active_id = str(state.get("active_session_id") or "")
        if saved_id and not _SESSION_ID_RE.fullmatch(saved_id):
            raise DeepyGatewayError("Mapping phiên Deepy hỏng; không thể tiếp tục phiên này.")
        if saved_id and active_id != saved_id:
            state = client.request_json("/deepy_api/control", "POST", {"action": "resume", "payload": {"id": saved_id}})
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                state = client.state()
                restoration = state.get("restoration") if isinstance(state.get("restoration"), dict) else {}
                if state.get("active_session_id") == saved_id and not restoration.get("pending"):
                    break
                time.sleep(0.5)
            restoration = state.get("restoration") if isinstance(state.get("restoration"), dict) else {}
            if state.get("active_session_id") != saved_id or restoration.get("pending"):
                raise DeepyGatewayError("Deepy chưa tải xong phiên riêng; thử lại sau.", 409)
        elif not saved_id:
            state = client.request_json("/deepy_api/control", "POST", {"action": "reset", "payload": {}})
            saved_id = str(state.get("active_session_id") or "")
            if not _SESSION_ID_RE.fullmatch(saved_id):
                raise DeepyGatewayError("Deepy chưa tạo được phiên riêng cho tài khoản.")
            gpu_sessions.set_deepy_session(pod_id, owner_id, saved_id)

        state = client.state()
        if state.get("busy") or state.get("active_session_id") != saved_id:
            raise DeepyGatewayError("GPU Deepy đang bận hoặc phiên đã đổi; thử lại sau.", 409)
        old_messages = _chat_payload(state).get("messages", [])
        old_count = len(old_messages) if isinstance(old_messages, list) else 0
        submission_id = uuid.uuid4().hex
        client.request_json(
            "/deepy_api/messages", "POST",
            {"text": message, "submission_id": submission_id, "steering": False},
            timeout=30, expected=(200, 202),
        )

        deadline = time.monotonic() + min(max(int(timeout_seconds), 60), 1800)
        while time.monotonic() < deadline:
            state = client.state()
            chat = _chat_payload(state)
            messages = chat.get("messages", [])
            messages = messages if isinstance(messages, list) else []
            acknowledged = submission_id in chat.get("acknowledged_submission_ids", [])
            restoration = state.get("restoration") if isinstance(state.get("restoration"), dict) else {}
            has_assistant_reply = bool(messages and isinstance(messages[-1], dict)
                                       and messages[-1].get("role") == "assistant")
            if (len(messages) > old_count and has_assistant_reply and not state.get("busy")
                    and not restoration.get("pending")):
                gpu_sessions.set_deepy_session(pod_id, owner_id, saved_id)
                return {
                    "ok": True,
                    "session_id": saved_id,
                    "messages": messages[-40:],
                    "media_ids": _recent_media_ids(messages[-40:]),
                    "deepy_type": str(state.get("deepy_type") or ""),
                    "multi_session": True,
                }
            if acknowledged and len(messages) > old_count and has_assistant_reply and not state.get("busy"):
                return {"ok": True, "session_id": saved_id, "messages": messages[-40:],
                        "media_ids": _recent_media_ids(messages[-40:]),
                        "deepy_type": str(state.get("deepy_type") or ""), "multi_session": True}
            time.sleep(1)
        raise DeepyGatewayError("Deepy chưa hoàn tất trong thời hạn chờ; phiên vẫn được giữ, không tự gửi lại.", 504)
