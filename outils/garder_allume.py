"""Garde l'ordinateur allumé tant que ce programme tourne : python outils/garder_allume.py [--heures 10].

Aucun réglage de Windows n'est modifié : la demande s'arrête avec le programme (fenêtre fermée ou Ctrl+C).
L'écran peut s'éteindre. Un capot fermé met quand même l'ordinateur en veille."""
import argparse
import ctypes
import sys
import time

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
STAY_AWAKE = ES_CONTINUOUS | ES_SYSTEM_REQUIRED
BACK_TO_NORMAL = ES_CONTINUOUS
CHECK_SECONDS = 30
SECONDS_PER_HOUR = 3600


def keep_awake(hours, kernel, sleep=time.sleep, clock=time.monotonic) -> None:
    """Demande à Windows de ne pas se mettre en veille pendant `hours` heures (None : jusqu'à l'arrêt du programme)."""
    if not kernel.SetThreadExecutionState(STAY_AWAKE):
        raise OSError("Windows a refusé de garder l'ordinateur allumé.")
    end = None if hours is None else clock() + hours * SECONDS_PER_HOUR
    try:
        while end is None or clock() < end:
            sleep(CHECK_SECONDS if end is None else min(CHECK_SECONDS, end - clock()))
    finally:
        kernel.SetThreadExecutionState(BACK_TO_NORMAL)


def windows_kernel():
    kernel = ctypes.windll.kernel32
    kernel.SetThreadExecutionState.argtypes = [ctypes.c_uint]
    kernel.SetThreadExecutionState.restype = ctypes.c_uint
    return kernel


def main() -> int:
    parser = argparse.ArgumentParser(description="Garde l'ordinateur allumé tant que ce programme tourne.")
    parser.add_argument("--heures", type=float, default=None,
                        help="Durée en heures. Sans cette option : jusqu'à la fermeture de la fenêtre.")
    options = parser.parse_args()
    if not hasattr(ctypes, "windll"):
        print("Ce programme sert sous Windows seulement.")
        return 1
    length = "jusqu'à la fermeture de cette fenêtre" if options.heures is None else f"pendant {options.heures:g} h"
    print(f"L'ordinateur reste allumé {length}. Gardez le chargeur branché et le capot ouvert.", flush=True)
    try:
        keep_awake(options.heures, windows_kernel())
    except KeyboardInterrupt:
        pass
    except OSError as error:
        print(error)
        return 1
    print("Terminé : l'ordinateur retrouve sa mise en veille habituelle.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
