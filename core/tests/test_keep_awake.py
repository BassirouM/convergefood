"""outils/garder_allume.py : l'ordinateur ne se met pas en veille pendant un long travail, sans toucher aux réglages."""
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from outils import garder_allume

STAY_AWAKE = 0x80000001  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
BACK_TO_NORMAL = 0x80000000  # ES_CONTINUOUS seul


class FakeWindows:
    """Tient la place de kernel32 : note chaque demande, et répond comme Windows (0 = refus)."""

    def __init__(self, answer=1):
        self.answer = answer
        self.requests = []

    def SetThreadExecutionState(self, flags):  # noqa: N802 (nom imposé par Windows)
        self.requests.append(flags)
        return self.answer


class FakeTime:
    def __init__(self, interrupt_after=None):
        self.now = 0.0
        self.interrupt_after = interrupt_after

    def clock(self):
        return self.now

    def sleep(self, seconds):
        if self.interrupt_after is not None and self.now >= self.interrupt_after:
            raise KeyboardInterrupt
        self.now += seconds


class KeepAwakeTests(SimpleTestCase):
    def test_windows_is_asked_to_stay_awake_then_set_back_to_normal(self):
        windows, fake = FakeWindows(), FakeTime()

        garder_allume.keep_awake(hours=1, kernel=windows, sleep=fake.sleep, clock=fake.clock)

        self.assertEqual(windows.requests, [STAY_AWAKE, BACK_TO_NORMAL])

    def test_it_stops_by_itself_after_the_given_number_of_hours(self):
        windows, fake = FakeWindows(), FakeTime()

        garder_allume.keep_awake(hours=2, kernel=windows, sleep=fake.sleep, clock=fake.clock)

        self.assertEqual(fake.now, 2 * 3600)

    def test_a_closed_window_or_ctrl_c_sets_windows_back_to_normal(self):
        windows, fake = FakeWindows(), FakeTime(interrupt_after=90)

        with self.assertRaises(KeyboardInterrupt):
            garder_allume.keep_awake(hours=None, kernel=windows, sleep=fake.sleep, clock=fake.clock)

        self.assertEqual(windows.requests[-1], BACK_TO_NORMAL)

    def test_a_refusal_from_windows_is_said_and_nothing_is_left_on(self):
        windows, fake = FakeWindows(answer=0), FakeTime()

        with self.assertRaises(OSError):
            garder_allume.keep_awake(hours=1, kernel=windows, sleep=fake.sleep, clock=fake.clock)

        self.assertEqual(fake.now, 0)

    def test_the_double_click_file_is_plain_windows_text_and_runs_the_tool_from_the_project(self):
        raw = (Path(settings.BASE_DIR) / "GARDER_ALLUME.bat").read_bytes()

        raw.decode("ascii")
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertIn(rb'".venv\Scripts\python.exe" outils\garder_allume.py', raw)
        for setting_changer in (b"powercfg", b"reg add", b"runas"):
            self.assertNotIn(setting_changer, raw.lower())
