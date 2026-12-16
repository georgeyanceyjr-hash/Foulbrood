"""Secure connections trust the CA list shipped with the app (a fresh Windows misses roots; Python on a Mac reads none)."""
import os
import ssl
import unittest
from pathlib import Path
from unittest import mock

import platform_support

BUNDLE = Path(platform_support.__file__).resolve().parent / 'vendor' / 'certifi' / 'cacert.pem'


class ShippedCertificates(unittest.TestCase):
    def test_bundle_ships_with_its_license(self):
        self.assertGreater(BUNDLE.read_text().count('BEGIN CERTIFICATE'), 100)
        self.assertIn('Mozilla Public License', (BUNDLE.parent / 'LICENSE').read_text())

    def test_default_contexts_use_it(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            platform_support.trust_shipped_certificates()
            self.assertEqual(os.environ['SSL_CERT_FILE'], str(BUNDLE))
            self.assertGreater(len(ssl.create_default_context().get_ca_certs()) + ssl.create_default_context().cert_store_stats()['x509_ca'], 100)

    def test_a_value_already_set_is_kept(self):
        with mock.patch.dict(os.environ, {'SSL_CERT_FILE': '/elsewhere.pem'}, clear=True):
            platform_support.trust_shipped_certificates()
            self.assertEqual(os.environ['SSL_CERT_FILE'], '/elsewhere.pem')


if __name__ == '__main__':
    unittest.main()
