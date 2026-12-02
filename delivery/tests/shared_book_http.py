"""Synthetic HTTPS acceptance. No production host or real book allowed."""
import hashlib
import json
import os
import ssl
import urllib.error
import urllib.request
import uuid

ORIGIN = "https://127.0.0.1:18972"
CA = ssl.create_default_context(cafile=os.environ["SHARED_BOOK_TEST_CA"])
OWNER = os.environ["SHARED_OWNER_TOKEN"]
EDITOR = os.environ["SHARED_EDITOR_TOKEN"]
OTHER = os.environ["SHARED_OTHER_TOKEN"]
BOOK = str(uuid.UUID(int=4))
OTHER_BOOK = str(uuid.UUID(int=1))
MEMBER = str(uuid.UUID(int=3))
SNAP = f"/v1/books/{BOOK}/snapshot"
MEMBERS = f"/v1/books/{BOOK}/members/{MEMBER}"


def call(path, token, method="GET", body=None, headers=None, expected=200):
    h = dict(headers or {})
    if token is not None:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(ORIGIN + path, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, context=CA, timeout=25) as r:
            status, result, response_headers = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        status, result, response_headers = e.code, e.read(), e.headers
    assert status == expected, (method, path, status, expected)
    assert response_headers.get("Cache-Control") == "no-store"
    return result, response_headers


def member(token, role, expected=200):
    return call(MEMBERS, token, "POST", json.dumps({"role": role}).encode(),
                {"Content-Type": "application/json"}, expected)


def put(token, op, base, data, expected=200):
    return call(SNAP, token, "PUT", data, {
        "Content-Type": "application/octet-stream",
        "X-Operation-Id": str(uuid.UUID(int=op)), "X-Base-Revision": str(base),
    }, expected)[0]


def main():
    # No permissive certificate override: default trust rejects the synthetic CA.
    try:
        urllib.request.urlopen(ORIGIN + SNAP, timeout=5)
        raise AssertionError("Untrusted certificate accepted")
    except urllib.error.URLError as e:
        assert isinstance(e.reason, ssl.SSLCertVerificationError), type(e.reason)
    call(SNAP, None, expected=401)
    call(SNAP, "0" * 64, expected=401)
    call(SNAP, OTHER, expected=404)
    call(f"/v1/books/{OTHER_BOOK}/snapshot", OWNER, expected=404)
    call(SNAP, EDITOR, expected=404)
    member(OTHER, "editor", 404)
    member(OWNER, "reader")
    assert call(SNAP, EDITOR)[1]["X-Book-Revision"] == "0"
    put(EDITOR, 101, 0, b"denied", 404)
    call(MEMBERS, OWNER, "POST", b"{}", {"Content-Type": "application/json"}, 422)
    assert call(SNAP, EDITOR)[1]["X-Book-Revision"] == "0"
    member(OWNER, "editor")
    data = b"synthetic snapshot A"
    r = json.loads(put(OWNER, 101, 0, data))
    assert r == {"operation_id": str(uuid.UUID(int=101)), "revision": 1,
                 "digest": hashlib.sha256(data).hexdigest()}
    assert json.loads(put(OWNER, 101, 0, data)) == r
    put(EDITOR, 101, 0, data, 409)
    put(EDITOR, 102, 0, b"stale", 409)
    put(OWNER, 101, 0, b"changed", 409)
    payload, h = call(SNAP, EDITOR)
    assert payload == data and h["X-Book-Revision"] == "1"
    assert json.loads(put(EDITOR, 103, 1, b"synthetic snapshot B"))["revision"] == 2
    member(OWNER, None)
    call(SNAP, EDITOR, expected=404)
    put(EDITOR, 103, 1, b"synthetic snapshot B", 404)
    put(OWNER, 104, 2, b"", 400)
    payload, h = call(SNAP, OWNER)
    assert payload == b"synthetic snapshot B" and h["X-Book-Revision"] == "2"
    print("SHARED_BOOK_HTTPS_AUTH_CONFLICT_REPLAY_REVOKE_PASS")


if __name__ == "__main__":
    main()
