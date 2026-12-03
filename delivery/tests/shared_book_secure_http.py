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


def wrap(transfer, recipient, sender_key, receiver_key, key=KEY, epoch=1):
    head = b"VKT1" + BOOK.bytes + OWNER.bytes + recipient.bytes + struct.pack(">q", epoch) + transfer.bytes
    head += fingerprint(sender_key.public_key()) + fingerprint(receiver_key.public_key())
    oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    sealed = head + receiver_key.public_key().encrypt(key, oaep)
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
    proof = secrets.token_bytes(32)
    ciphertext = receiver.public_key().encrypt(proof, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    signature = sender.sign(b'VENTRY-ENROLLMENT-PROOF-V1\x00' + packet + ciphertext, ec.ECDSA(hashes.SHA256()))
    challenge = ciphertext + struct.pack('>H', len(signature)) + signature
    offer = {"transfer_id": str(transfer), "device_id": str(DEVICE),
             "invite_digest": sha(INVITE.encode()), "device_digest": sha(DEVICE_TOKEN.encode()),
             "role": "editor", "epoch": 1, "packet_hex": packet.hex(),
             "proof_digest": sha(proof.hex().encode()), "challenge_hex": challenge.hex()}
    encoded = json.dumps(offer).encode()
    call(ROOT + "/invites", DEVICE_TOKEN, "POST", encoded, {"Content-Type": "application/json"}, 404)
    call(ROOT + "/invites", OWNER_TOKEN, "POST", encoded, {"Content-Type": "application/json"})
    call(ROOT + "/claim", secrets.token_hex(32), "POST", b"", {"X-Invite-Token": INVITE}, 404)
    pending, _ = call(ROOT + "/claim", DEVICE_TOKEN, "POST", b"", {"X-Invite-Token": INVITE})
    offer_read = json.loads(pending)
    assert offer_read == {"epoch":1,"transfer_id":str(transfer),"packet_hex":packet.hex(),"challenge_hex":challenge.hex()}
    call(ROOT + "/snapshot", DEVICE_TOKEN, expected=404)
    call(ROOT + "/self", DEVICE_TOKEN, expected=404)
    call(ROOT + "/confirm", DEVICE_TOKEN, "POST", b"", {"X-Invite-Token": INVITE,"X-Enrollment-Proof":secrets.token_hex(32)}, 404)
    call(ROOT + "/snapshot", DEVICE_TOKEN, expected=404)
    sender.public_key().verify(packet[526:], packet[:524], ec.ECDSA(hashes.SHA256()))
    oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    received = receiver.decrypt(packet[140:524], oaep)
    assert received == KEY
    signed_challenge = bytes.fromhex(offer_read["challenge_hex"])
    assert struct.unpack(">H", signed_challenge[384:386])[0] == len(signed_challenge)-386
    sender.public_key().verify(signed_challenge[386:], b"VENTRY-ENROLLMENT-PROOF-V1\x00" + packet + signed_challenge[:384], ec.ECDSA(hashes.SHA256()))
    decoded_proof = receiver.decrypt(signed_challenge[:384], oaep)
    assert decoded_proof == proof
    headers = {"X-Invite-Token": INVITE, "X-Enrollment-Proof":decoded_proof.hex()}
    returned, h = call(ROOT + "/confirm", DEVICE_TOKEN, "POST", b"", headers)
    assert returned == packet and h["X-Transfer-Id"] == str(transfer) and h["X-Key-Epoch"] == "1"
    assert call(ROOT + "/confirm", DEVICE_TOKEN, "POST", b"", headers)[0] == packet
    assert json.loads(call(ROOT + "/claim", DEVICE_TOKEN, "POST", b"", {"X-Invite-Token": INVITE})[0]) == offer_read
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
    def team(path, token=OWNER_TOKEN, expected=200):
        body, _ = call(ROOT + path, token, expected=expected)
        return json.loads(body) if expected == 200 else None
    def role(token, op, device, before, after, expected=200, version=0):
        data = json.dumps({"operation_id": str(op), "expected_role": before, "role": after, "expected_role_version": version}).encode()
        call(ROOT + f"/team/{device}/role", token, "POST", data, {"Content-Type":"application/json"}, expected)
    assert team("/self")["role"] == "owner"
    assert team("/self", DEVICE_TOKEN)["role"] == "editor"
    team("/team", DEVICE_TOKEN, 404)
    team("/team/audit", DEVICE_TOKEN, 404)
    roster = team("/team")
    assert roster["devices"] == [
        {"device_id":str(OWNER),"role":"owner","revoked":False,"role_version":0},
        {"device_id":str(DEVICE),"role":"editor","revoked":False,"role_version":0}]
    assert len(roster["invites"]) == 1
    assert set(roster["invites"][0]) == {"transfer_id","device_id","role","epoch","expires_at","status"}
    assert roster["invites"][0]["status"] == "claimed"
    change = uuid.uuid4()
    role(DEVICE_TOKEN, change, DEVICE, "editor", "reader", 404)
    role(OWNER_TOKEN, change, OWNER, "editor", "reader", 400)
    role(OWNER_TOKEN, change, DEVICE, "editor", "reader")
    role(OWNER_TOKEN, change, DEVICE, "editor", "reader")
    role(OWNER_TOKEN, change, DEVICE, "reader", "editor", 409)
    role(OWNER_TOKEN, uuid.uuid4(), DEVICE, "editor", "reader", 409)
    assert team("/self", DEVICE_TOKEN)["role"] == "reader"
    call(ROOT + "/snapshot", DEVICE_TOKEN)
    denied = uuid.uuid4()
    put(DEVICE_TOKEN, denied, 1, 1, snapshot(KEY, denied, 1, 1, b"reader write"), expected=404)
    upgrade = uuid.uuid4()
    role(OWNER_TOKEN, upgrade, DEVICE, "reader", "editor", version=1)
    # Delayed replay of prior operation never reverses a newer decision.
    role(OWNER_TOKEN, change, DEVICE, "editor", "reader")
    assert team("/self", DEVICE_TOKEN)["role"] == "editor"
    # ABA: editor -> reader -> editor. A never-executed delayed command
    # with the original editor generation must not demote again.
    role(OWNER_TOKEN, uuid.uuid4(), DEVICE, "editor", "reader", 409, version=0)
    role(OWNER_TOKEN, change, DEVICE, "editor", "reader", 409, version=2)
    assert team("/self", DEVICE_TOKEN)["role"] == "editor"
    assert team("/team")["devices"][1]["role_version"] == 2
    events = team("/team/audit")["events"]
    assert len(events) == 2 and {v["operation_id"] for v in events} == {str(change),str(upgrade)}
    assert all(set(v) == {"operation_id","actor_id","device_id","before_role","after_role","changed_at"} for v in events)
    op2 = uuid.uuid4()
    encrypted2 = snapshot(received, op2, 1, 1, b"editor write")
    assert json.loads(put(DEVICE_TOKEN, op2, 1, 1, encrypted2))["revision"] == 2
    # A second recipient stays active through revocation.
    survivor = uuid.UUID(int=83)
    survivor_token = secrets.token_hex(32)
    survivor_invite = secrets.token_hex(32)
    survivor_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    survivor_transfer = uuid.uuid4()
    survivor_packet = wrap(survivor_transfer, survivor, sender, survivor_key)
    survivor_proof = secrets.token_bytes(32)
    sc = survivor_key.public_key().encrypt(survivor_proof, oaep)
    ss = sender.sign(b"VENTRY-ENROLLMENT-PROOF-V1\x00" + survivor_packet + sc, ec.ECDSA(hashes.SHA256()))
    so = {"transfer_id":str(survivor_transfer),"device_id":str(survivor),
          "invite_digest":sha(survivor_invite.encode()),"device_digest":sha(survivor_token.encode()),
          "role":"reader","epoch":1,"packet_hex":survivor_packet.hex(),
          "proof_digest":sha(survivor_proof.hex().encode()),"challenge_hex":(sc+struct.pack(">H",len(ss))+ss).hex()}
    call(ROOT+"/invites", OWNER_TOKEN, "POST", json.dumps(so).encode(), {"Content-Type":"application/json"})
    call(ROOT+"/confirm", survivor_token, "POST", b"", {"X-Invite-Token":survivor_invite,"X-Enrollment-Proof":survivor_proof.hex()})
    assert team("/self", survivor_token)["role"] == "reader"
    rotation = uuid.uuid4()
    new_key = AESGCM.generate_key(bit_length=256)
    rotated = snapshot(new_key, rotation, 2, 2, b"rotated")
    def frame(packets):
        manifest=json.dumps(packets,separators=(",",":")).encode()
        return b"VRT1"+struct.pack(">I",len(manifest))+manifest+rotated
    delivered = wrap(rotation, survivor, sender, survivor_key, new_key, 2)
    packets=[{"device_id":str(survivor),"packet_hex":delivered.hex()}]
    full=frame(packets)
    call(ROOT+"/key",survivor_token,expected=404)
    put(OWNER_TOKEN, rotation, 2, 2, rotated, "/rotate", DEVICE, 400)
    put(DEVICE_TOKEN, rotation, 2, 2, full, "/rotate", DEVICE, 404)
    put(OWNER_TOKEN, rotation, 2, 2, frame([]), "/rotate", DEVICE, 409)
    put(OWNER_TOKEN, rotation, 2, 2, frame([{"device_id":str(DEVICE),"packet_hex":delivered.hex()}]), "/rotate", DEVICE, 409)
    assert team("/self", survivor_token)["epoch"]==1
    assert team("/self", DEVICE_TOKEN)["epoch"]==1
    rotated_receipt = json.loads(put(OWNER_TOKEN, rotation, 2, 2, full, "/rotate", DEVICE))
    assert rotated_receipt["epoch"] == 2 and rotated_receipt["revision"] == 3 and rotated_receipt["digest"]==sha(rotated)
    assert json.loads(put(OWNER_TOKEN, rotation, 2, 2, full, "/rotate", DEVICE)) == rotated_receipt
    put(OWNER_TOKEN, rotation, 2, 2, frame([]), "/rotate", DEVICE, 409)
    received_packet, kh = call(ROOT+"/key",survivor_token)
    assert received_packet==delivered and kh["X-Key-Epoch"]=="2" and kh["X-Transfer-Id"]==str(rotation)
    sender.public_key().verify(received_packet[526:],received_packet[:524],ec.ECDSA(hashes.SHA256()))
    assert survivor_key.decrypt(received_packet[140:524],oaep)==new_key
    survivor_snapshot,_=call(ROOT+"/snapshot",survivor_token)
    assert AESGCM(new_key).decrypt(survivor_snapshot[52:64],survivor_snapshot[64:],survivor_snapshot[:64])==b"rotated"
    call(ROOT+"/key",DEVICE_TOKEN,expected=404)
    call(ROOT+"/key",OWNER_TOKEN,expected=404)
    call(ROOT + "/snapshot", DEVICE_TOKEN, expected=404)
    team("/self", DEVICE_TOKEN, 404)
    assert team("/team")["devices"][1] == {"device_id":str(DEVICE),"role":None,"revoked":True,"role_version":2}
    role(OWNER_TOKEN, uuid.uuid4(), DEVICE, "reader", "editor", 404)
    call(ROOT + "/claim", DEVICE_TOKEN, "POST", b"", {"X-Invite-Token": INVITE}, 404)
    call(ROOT + "/confirm", DEVICE_TOKEN, "POST", b"", headers, 404)
    put(DEVICE_TOKEN, op2, 1, 1, encrypted2, expected=404)
    old = uuid.uuid4()
    put(OWNER_TOKEN, old, 3, 1, snapshot(KEY, old, 3, 1, b"old epoch"), expected=409)
    fetched, h = call(ROOT + "/snapshot", OWNER_TOKEN)
    assert fetched == rotated and h["X-Key-Epoch"] == "2"
    assert AESGCM(new_key).decrypt(fetched[52:64], fetched[64:], fetched[:64]) == b"rotated"
    print("SHARED_BOOK_SECURE_HTTPS_VKT1_VSB1_INVITE_ROTATION_PASS")


if __name__ == "__main__":
    main()
