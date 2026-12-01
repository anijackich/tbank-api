import ssl

from tbank_api.transport.tls import ssl_context


def test_context_trusts_the_pinned_russian_root() -> None:
    context = ssl_context()
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname
    subjects = [str(cert.get('subject')) for cert in context.get_ca_certs()]
    assert any("('commonName', 'Russian Trusted Root CA')" in s for s in subjects)
