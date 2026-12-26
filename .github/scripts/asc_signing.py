#!/usr/bin/env python3
"""App Store Connect API ile geçici dağıtım imzası.

  setup   : anahtar + CSR üretir, Apple Distribution sertifikası ve IOS_APP_STORE
            profili oluşturur, dosyaları OUT klasörüne yazar.
  cleanup : setup'ın oluşturduğu profili siler, sertifikayı iptal eder.

Ortam: ASC_KEY_PATH, ASC_KEY_ID, ASC_ISSUER_ID, BUNDLE_ID, OUT (klasör), PROFILE_NAME.
Kayıtlı cihaz gerektirmez (App Store profili cihaz listesi içermez).
"""
import base64, json, os, sys, time, secrets

import jwt, requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

API = "https://api.appstoreconnect.apple.com/v1"
OUT = os.environ["OUT"]
STATE = os.path.join(OUT, "state.json")


def token():
    with open(os.environ["ASC_KEY_PATH"]) as f:
        key = f.read()
    now = int(time.time())
    return jwt.encode(
        {"iss": os.environ["ASC_ISSUER_ID"], "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"},
        key, algorithm="ES256", headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})


def call(method, path, body=None):
    r = requests.request(method, API + path, json=body,
                         headers={"Authorization": "Bearer " + token()}, timeout=60)
    if r.status_code >= 300:
        print(f"{method} {path} -> {r.status_code}\n{r.text}", file=sys.stderr)
        r.raise_for_status()
    return r.json() if r.text else {}


def setup():
    os.makedirs(OUT, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    csr = (x509.CertificateSigningRequestBuilder()
           .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MisafirGeliyor CI")]))
           .sign(key, hashes.SHA256()))
    csr_pem = csr.public_bytes(serialization.Encoding.PEM).decode()

    cert = call("POST", "/certificates", {"data": {"type": "certificates", "attributes": {
        "certificateType": "IOS_DISTRIBUTION", "csrContent": csr_pem}}})["data"]
    state = {"certificate": cert["id"]}
    with open(STATE, "w") as f:
        json.dump(state, f)
    der = base64.b64decode(cert["attributes"]["certificateContent"])
    x = x509.load_der_x509_certificate(der)

    password = secrets.token_hex(16)
    enc = (serialization.PrivateFormat.PKCS12.encryption_builder()
           .kdf_rounds(50000)
           .key_cert_algorithm(pkcs12.PBES.PBESv1SHA1And3KeyTripleDESCBC)
           .hmac_hash(hashes.SHA1())
           .build(password.encode()))
    with open(os.path.join(OUT, "dist.p12"), "wb") as f:
        f.write(pkcs12.serialize_key_and_certificates(b"MisafirGeliyor CI", key, x, None, enc))
    with open(os.path.join(OUT, "p12pass"), "w") as f:
        f.write(password)

    bid = os.environ["BUNDLE_ID"]
    ids = [d for d in call("GET", f"/bundleIds?filter[identifier]={bid}&limit=200")["data"]
           if d["attributes"]["identifier"] == bid]
    if not ids:
        sys.exit(f"Bundle id bulunamadı: {bid}")

    prof = call("POST", "/profiles", {"data": {"type": "profiles",
        "attributes": {"name": os.environ["PROFILE_NAME"], "profileType": "IOS_APP_STORE"},
        "relationships": {
            "bundleId": {"data": {"type": "bundleIds", "id": ids[0]["id"]}},
            "certificates": {"data": [{"type": "certificates", "id": cert["id"]}]}}}})["data"]
    state["profile"] = prof["id"]
    with open(STATE, "w") as f:
        json.dump(state, f)
    with open(os.path.join(OUT, "app.mobileprovision"), "wb") as f:
        f.write(base64.b64decode(prof["attributes"]["profileContent"]))
    print("Sertifika:", cert["id"], "Profil:", prof["id"], prof["attributes"].get("uuid"))


def cleanup():
    if not os.path.exists(STATE):
        return
    with open(STATE) as f:
        state = json.load(f)
    if "profile" in state:
        try:
            call("DELETE", f"/profiles/{state['profile']}")
        except Exception as e:
            print("Profil silinemedi:", e)
    if "certificate" in state:
        try:
            call("DELETE", f"/certificates/{state['certificate']}")
        except Exception as e:
            print("Sertifika iptal edilemedi:", e)
    print("Temizlendi:", state)


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
