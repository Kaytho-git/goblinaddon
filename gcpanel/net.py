"""HTTPS for the program's own downloads (update.py, wowapi.py). The prebuilt program (PyInstaller) carries its own
OpenSSL, which looks for the root certificates where they were on the machine it was built on – on another Linux
(Fedora: /etc/pki) and on Mac none are found ("CERTIFICATE_VERIFY_FAILED"). So: the system's defaults (Windows: its
certificate store), plus the system's bundle file wherever the distribution keeps it, plus certifi's bundle."""
import os
import ssl
import urllib.request

# where Linux distributions and BSD/Mac keep the bundle of root certificates
SYSTEM_BUNDLES = (
    "/etc/ssl/certs/ca-certificates.crt",                 # Debian, Ubuntu, Arch, Gentoo
    "/etc/pki/tls/certs/ca-bundle.crt",                   # Fedora, RHEL
    "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",  # Fedora, RHEL
    "/etc/ssl/ca-bundle.pem",                             # openSUSE
    "/etc/ssl/cert.pem",                                  # Alpine, Mac, BSD
)

_ctx = None


def context():
    global _ctx
    if _ctx is None:
        ctx = ssl.create_default_context()
        for path in SYSTEM_BUNDLES:
            if os.path.isfile(path):
                try:
                    ctx.load_verify_locations(cafile=path)
                    break
                except (OSError, ssl.SSLError):
                    pass
        try:
            import certifi  # noqa: PLC0415 – comes with the prebuilt program (requirements.txt)
            ctx.load_verify_locations(cafile=certifi.where())
        except (ImportError, OSError, ssl.SSLError):
            pass
        _ctx = ctx
    return _ctx


def urlopen(req, timeout):
    return urllib.request.urlopen(req, timeout=timeout, context=context())
