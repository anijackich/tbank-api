import hashlib
import ssl
from functools import cache
from importlib.resources import files
from typing import Final

import certifi

from tbank_api.errors import TransportError

_ROOT_FILE: Final = 'russian-trusted-root-ca.pem'
_ROOT_SHA256: Final = 'd26d2d0231b7c39f92cc738512ba54103519e4405d68b5bd703e9788ca8ecf31'


@cache
def ssl_context() -> ssl.SSLContext:
    pem = files('tbank_api').joinpath('_certs', _ROOT_FILE).read_text(encoding='ascii')
    if hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest() != _ROOT_SHA256:
        raise TransportError(f'bundled {_ROOT_FILE} does not match its pinned fingerprint')
    context = ssl.create_default_context(cafile=certifi.where())
    context.load_verify_locations(cadata=pem)
    return context
