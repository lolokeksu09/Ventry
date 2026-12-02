"""Isolated HTTPS round trip with real VKT1/VSB1 cryptography; no live books."""
import hashlib
import json
import os
import secrets
import ssl
import struct
import urllib.error
import urllib.request
import uuid
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ORIGIN = "https://127.0.0.1:18972"
CA = ssl.create_default_context(cafile=os.environ["SHARED_BOOK_TEST_CA"])
BOOK = uuid.UUID(int=80)
OWNER = uuid.UUID(int=81)
DEVICE = uuid.UUID(int=82)
OWNER_TOKEN = os.environ["SHARED_SECURE_OWNER_TOKEN"]
DEVICE_TOKEN = secrets.token_hex(32)
INVITE = secrets.token_hex(32)
ROOT = f"/v2/books/{BOOK}"
KEY = AESGCM.generate_key(bit_length=256)


def call(path, token, method="GET", body=None, headers=None, expected=200):
    h = dict(headers or {})
    if token is not None:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(ORIGIN + path, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, context=CA, timeout=25) as r:
            status, result, rh = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        status, result, rh = e.code, e.read(), e.headers
    assert status == expected, (method, path, status, expected)
    assert rh.get("Cache-Control") == "no-store"
    return result, rh


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(key):
    return hashlib.sha256(key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).digest()


def wrap(transfer, recipient, sender_key, receiver_key):
    head = b"VKT1" + BOOK.bytes + OWNER.bytes + recipient.bytes + struct.pack(">q", 1) + transfer.bytes
    head += fingerprint(sender_key.public_key()) + fingerprint(receiver_key.public_key())
    oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    sealed = head + receiver_key.public_key().encrypt(KEY, oaep)
    assert len(sealed) == 524
    sig = sender_key.sign(sealed, ec.ECDSA(hashes.SHA256()))
    return sealed + struct.pack(">H", len(sig)) + sig


def snapshot(key, op, base, epoch, plain):
    nonce = secrets.token_bytes(12)
    head = b"VSB1" + BOOK.bytes + struct.pack(">q", epoch) + op.bytes + struct.pack(">q", base) + nonce
    return head + AESGCM(key).encrypt(nonce, plain, head)


def put(token, op, base, epoch, payload, path="/snapshot", revoke=None, expected=200):
    h = {"Content-Type": "application/octet-stream", "X-Operation-Id": str(op),
         "X-Base-Revision": str(base), "X-Key-Epoch": str(epoch)}
    if revoke is not None:
        h["X-Revoke-Device"] = str(revoke)
    return call(ROOT + path, token, "PUT", payload, h, expected)[0]


def main():
    call(ROOT + "/snapshot", None, expected=401)
    call(ROOT + "/snapshot", DEVICE_TOKEN, expected=404)
    call("/v2/books/" + str(uuid.UUID(int=20)) + "/snapshot", OWNER_TOKEN, expected=404)
    sender = ec.generate_private_key(ec.SECP256R1())
    receiver = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    transfer = uuid.uuid4()
    packet = wrap(transfer, DEVICE, sender, receiver)
    offer = {"transfer_id": str(transfer), "device_id": str(DEVICE),
             "invite_digest": sha(INVITE.encode()), "device_digest": sha(DEVICE_TOKEN.encode()),
             "role": "editor", "epoch": 1, "packet_hex": packet.hex()}
    encoded = json.dumps(offer).encode()
    call(ROOT + "/invites", DEVICE_TOKEN, "POST", encoded, {"Content-Type": "application/json"}, 404)
    call(ROOT + "/invites", OWNER_TOKEN, "POST", encoded, {"Content-Type": "application/json"})
    call(ROOT + "/claim", secrets.token_hex(32), "POST", b"", {"X-Invite-Token": INVITE}, 404)
    returned, h = call(ROOT + "/claim", DEVICE_TOKEN, "POST", b"", {"X-Invite-Token": INVITE})
    assert returned == packet and h["X-Transfer-Id"] == str(transfer) and h["X-Key-Epoch"] == "1"
    sender.public_key().verify(returned[526:], returned[:524], ec.ECDSA(hashes.SHA256()))
    received = receiver.decrypt(returned[140:524], padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    assert received == KEY
    assert call(ROOT + "/claim", DEVICE_TOKEN, "POST", b"", {"X-Invite-Token": INVITE})[0] == packet
    op = uuid.uuid4()
    plain = b'{"synthetic":"ledger"}'
    encrypted = snapshot(KEY, op, 0, 1, plain)
    receipt = json.loads(put(OWNER_TOKEN, op, 0, 1, encrypted))
    assert receipt == {"operation_id": str(op), "revision": 1, "epoch": 1, "digest": sha(encrypted)}
    assert json.loads(put(OWNER_TOKEN, op, 0, 1, encrypted)) == receipt
    fetched, h = call(ROOT + "/snapshot", DEVICE_TOKEN)
    assert fetched == encrypted and h["X-Key-Epoch"] == "1" and h["X-Book-Revision"] == "1"
    assert AESGCM(received).decrypt(fetched[52:64], fetched[64:], fetched[:64]) == plain
    conflict = uuid.uuid4()
    put(DEVICE_TOKEN, conflict, 0, 1, snapshot(received, conflict, 0, 1, b"stale"), expected=409)
    op2 = uuid.uuid4()
    encrypted2 = snapshot(received, op2, 1, 1, b"editor write")
    assert json.loads(put(DEVICE_TOKEN, op2, 1, 1, encrypted2))["revision"] == 2
    rotation = uuid.uuid4()
    new_key = AESGCM.generate_key(bit_length=256)
    rotated = snapshot(new_key, rotation, 2, 2, b"rotated")
    put(DEVICE_TOKEN, rotation, 2, 2, rotated, "/rotate", DEVICE, 404)
    rotated_receipt = json.loads(put(OWNER_TOKEN, rotation, 2, 2, rotated, "/rotate", DEVICE))
    assert rotated_receipt["epoch"] == 2 and rotated_receipt["revision"] == 3
    assert json.loads(put(OWNER_TOKEN, rotation, 2, 2, rotated, "/rotate", DEVICE)) == rotated_receipt
    call(ROOT + "/snapshot", DEVICE_TOKEN, expected=404)
    call(ROOT + "/claim", DEVICE_TOKEN, "POST", b"", {"X-Invite-Token": INVITE}, 404)
    put(DEVICE_TOKEN, op2, 1, 1, encrypted2, expected=404)
    old = uuid.uuid4()
    put(OWNER_TOKEN, old, 3, 1, snapshot(KEY, old, 3, 1, b"old epoch"), expected=409)
    fetched, h = call(ROOT + "/snapshot", OWNER_TOKEN)
    assert fetched == rotated and h["X-Key-Epoch"] == "2"
    assert AESGCM(new_key).decrypt(fetched[52:64], fetched[64:], fetched[:64]) == b"rotated"
    print("SHARED_BOOK_SECURE_HTTPS_VKT1_VSB1_INVITE_ROTATION_PASS")


if __name__ == "__main__":
    main()
