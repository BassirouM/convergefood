"""Les tests ne sortent jamais de cet ordinateur : aucune requête Internet, même par erreur."""
import socket

from django.conf import settings
from django.test import SimpleTestCase

from core import testing


class LocalOnlyTests(SimpleTestCase):
    def test_only_this_computer_is_a_permitted_destination(self):
        for host in ("127.0.0.1", "::1", "localhost", "essai.localhost", "", None):
            with self.subTest(host=host):
                self.assertTrue(testing.is_local(host))
        for host in ("192.0.2.1", "10.0.0.5", "kc.kobotoolbox.org", "example.org", "2001:db8::1"):
            with self.subTest(host=host):
                self.assertFalse(testing.is_local(host))

    def test_a_connection_elsewhere_is_refused_before_anything_leaves(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            with self.assertRaises(testing.OutsideNetworkError):
                probe.connect(("192.0.2.1", 80))  # adresse réservée à la documentation : jamais jointe
        with self.assertRaises(testing.OutsideNetworkError):
            socket.getaddrinfo("kc.kobotoolbox.org", 443)
        testing.VIOLATIONS.clear()  # ces deux refus sont voulus : ils ne comptent pas comme des fautes

    def test_the_guard_is_the_test_runner_of_the_project(self):
        self.assertEqual(settings.TEST_RUNNER, "core.testing.LocalOnlyRunner")


class TemporaryFilesTests(SimpleTestCase):
    """Les tests ne laissent rien hors du projet : leurs fichiers temporaires vont dans instance/essais/."""

    def test_temporary_files_of_the_tests_stay_in_the_project(self):
        import tempfile
        from pathlib import Path

        root = (Path(settings.BASE_DIR) / "instance" / "essais").resolve()

        self.assertTrue(Path(tempfile.gettempdir()).resolve().is_relative_to(root))
        self.assertTrue(Path(settings.MEDIA_ROOT).resolve().is_relative_to(root))
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(Path(folder).resolve().is_relative_to(root))
