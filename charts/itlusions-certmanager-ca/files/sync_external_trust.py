"""Keeps a ConfigMap's ca.crt in sync with a partner organization's own WebFinger-advertised CA
certificate, instead of a human re-pasting a PEM by hand every time that organization rotates
their CA - see ITL.CertManager.CA/docs/1-overview/1.6-offline-root.md's own rotation section for
why that manual re-send is exactly the failure mode this closes.

Does the real RFC 7033 WebFinger lookup, not an assumed URL: GET
https://{DOMAIN}/.well-known/webfinger?resource=acct:{IDENTIFIER}@{DOMAIN}&rel={CA_CERT_REL},
follow the returned href, fetch the cert, sanity-check it is actually a PEM certificate, and
only then overwrite the target ConfigMap - and only if the content actually changed, so this
doesn't touch anything, loudly or quietly, on every single run when nothing rotated.
"""

import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

DOMAIN = os.environ["DOMAIN"]
IDENTIFIER = os.environ["IDENTIFIER"]
CA_CERT_REL = os.environ["CA_CERT_REL"]
TARGET_CONFIGMAP = os.environ["TARGET_CONFIGMAP"]
TARGET_NAMESPACE = os.environ["TARGET_NAMESPACE"]


def http_get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/jrd+json, application/json, */*"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, resp.read()


def kubectl(*args, check=True, input_text=None):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True, input=input_text)
    if check and result.returncode != 0:
        print(f"kubectl {' '.join(args)} failed: {result.stderr}", file=sys.stderr)
        sys.exit(1)
    return result


def discover_cert_url():
    resource = f"acct:{IDENTIFIER}@{DOMAIN}"
    url = (
        f"https://{DOMAIN}/.well-known/webfinger"
        f"?resource={urllib.parse.quote(resource)}&rel={urllib.parse.quote(CA_CERT_REL)}"
    )
    status, body = http_get(url)
    if status != 200:
        print(f"WebFinger lookup at {url} returned HTTP {status}", file=sys.stderr)
        sys.exit(1)

    links = json.loads(body).get("links", [])
    for link in links:
        if link.get("rel") == CA_CERT_REL and link.get("href"):
            return link["href"]
    print(f"No link with rel={CA_CERT_REL!r} in WebFinger response from {url}", file=sys.stderr)
    sys.exit(1)


def fetch_cert(cert_url):
    status, body = http_get(cert_url)
    if status != 200:
        print(f"Fetching {cert_url} returned HTTP {status}", file=sys.stderr)
        sys.exit(1)
    pem = body.decode("utf-8", errors="replace").strip()
    if "-----BEGIN CERTIFICATE-----" not in pem or "-----END CERTIFICATE-----" not in pem:
        print(f"{cert_url} did not return a PEM certificate - refusing to write it", file=sys.stderr)
        sys.exit(1)
    return pem


def current_configmap_cert():
    result = kubectl(
        "get", "configmap", TARGET_CONFIGMAP, "-n", TARGET_NAMESPACE,
        "-o", "jsonpath={.data.ca\\.crt}", check=False,
    )
    return result.stdout if result.returncode == 0 else None


def main():
    try:
        cert_url = discover_cert_url()
        pem = fetch_cert(cert_url)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        print(f"FAILED: {e}", file=sys.stderr)
        sys.exit(1)

    existing = current_configmap_cert()
    if existing is not None and existing.strip() == pem.strip():
        print(f"{TARGET_CONFIGMAP}/{TARGET_NAMESPACE}: ca.crt unchanged, nothing to do")
        return

    manifest = kubectl(
        "create", "configmap", TARGET_CONFIGMAP,
        "-n", TARGET_NAMESPACE,
        f"--from-literal=ca.crt={pem}",
        "--dry-run=client", "-o", "json",
    ).stdout
    kubectl("apply", "-n", TARGET_NAMESPACE, "-f", "-", input_text=manifest)
    verb = "Updated" if existing is not None else "Created"
    print(f"{verb} {TARGET_CONFIGMAP}/{TARGET_NAMESPACE} from {cert_url}")


if __name__ == "__main__":
    main()
