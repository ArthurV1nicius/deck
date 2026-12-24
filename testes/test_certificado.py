"""Certificado do https no Wi-Fi, conferido pelo openssl."""
import shutil
import subprocess
import unittest

import apoio  # noqa: F401 - prepara as pastas
import certificado


@unittest.skipUnless(shutil.which("openssl"), "falta o openssl")
class Certificado(unittest.TestCase):
    def conferir(self, criar):
        certificado.PASTA.mkdir(parents=True, exist_ok=True)
        criar(None, None)
        for ip, vale in (("192.168.0.10", True), ("10.1.2.3", True), ("8.8.8.8", False)):
            with self.subTest(ip):
                arq = certificado.PASTA / f"{ip}.pem"
                criar(ip, arq)
                r = subprocess.run(["openssl", "verify", "-x509_strict", "-CAfile", certificado.AUTORIDADE, "-verify_ip",
                                    ip, arq], capture_output=True, text=True)
                self.assertEqual(r.returncode == 0, vale, r.stdout + r.stderr)
        if not apoio.WINDOWS:
            self.assertEqual(certificado.CHAVE.stat().st_mode & 0o777, 0o600)
            self.assertEqual(arq.stat().st_mode & 0o777, 0o600)
        self.assertEqual([a.name for a in certificado.PASTA.glob("novo.*")], [])

    def test_pelo_openssl(self):
        self.conferir(certificado._com_openssl)

    def test_pelo_cryptography(self):
        try:
            import cryptography  # noqa: F401
        except ImportError:
            self.skipTest("falta o cryptography")
        self.conferir(certificado._com_cryptography)


if __name__ == "__main__":
    unittest.main()
