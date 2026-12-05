"""OAuth sintetis untuk CI. Hanya menerima public key RSA, bukan private key."""

import base64
import json
import re
import secrets
import threading
import time
from urllib.parse import parse_qs

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

AUD = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/drive.readonly"
GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"
EMAIL = "pilun-ci@example.invalid"
TOKEN_PATH = "/token"

def _segment(s):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", s):
        raise ValueError()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def _object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError()
        out[key] = value
    return out

def _json_segment(s):
    obj = json.loads(_segment(s).decode("utf-8"), object_pairs_hook=_object)
    if not isinstance(obj, dict):
        raise ValueError()
    return obj

class OAuth:
    def __init__(self, public_pem, ttl=300):
        self.public = serialization.load_pem_public_key(public_pem)
        if not isinstance(self.public, rsa.RSAPublicKey) or self.public.key_size < 2048:
            raise ValueError("fixture memerlukan public key RSA >=2048 bit")
        if not 1 <= ttl <= 3600:
            raise ValueError("ttl fixture tidak sah")
        self.ttl = ttl
        self.lock = threading.Lock()
        self.tokens = {}
        self.issued = 0

    def exchange(self, raw):
        if len(raw) > 16_384:
            raise ValueError()
        fields = parse_qs(
            raw.decode("ascii"), keep_blank_values=True,
            strict_parsing=True, max_num_fields=2,
        )
        if set(fields) != {"grant_type", "assertion"}:
            raise ValueError()
        if fields["grant_type"] != [GRANT] or len(fields["assertion"]) != 1:
            raise ValueError()
        head, body, sig = fields["assertion"][0].split(".")
        header = _json_segment(head)
        if header.get("alg") != "RS256" or header.get("typ") != "JWT":
            raise ValueError()
        try:
            self.public.verify(
                _segment(sig), (head + "." + body).encode("ascii"),
                padding.PKCS1v15(), hashes.SHA256(),
            )
        except InvalidSignature:
            raise ValueError() from None
        c = _json_segment(body)
        if (c.get("iss"), c.get("aud"), c.get("scope")) != (EMAIL, AUD, SCOPE):
            raise ValueError()
        if "sub" in c:
            raise ValueError()
        iat, exp = c.get("iat"), c.get("exp")
        now = int(time.time())
        if type(iat) is not int or type(exp) is not int:
            raise ValueError()
        if not (iat <= now + 30 and now < exp and 0 < exp - iat <= 3600):
            raise ValueError()
        token = secrets.token_urlsafe(32)
        with self.lock:
            instant = time.monotonic()
            self.tokens = {t: e for t, e in self.tokens.items() if e > instant}
            self.tokens[token] = instant + self.ttl
            self.issued += 1
        return {"access_token": token, "token_type": "Bearer", "expires_in": self.ttl}

    def accepts(self, authorization):
        scheme, _, token = (authorization or "").partition(" ")
        if scheme != "Bearer" or not token:
            return False
        with self.lock:
            return self.tokens.get(token, 0) > time.monotonic()
