"""Sound of this PC: the audio services, the default output and its volume. It only reads.

Windows is asked through Core Audio, its own interface for sound. The names of the devices are
never read, because they may say who owns them.
"""

from ctypes import (
    HRESULT,
    POINTER,
    WINFUNCTYPE,
    Structure,
    byref,
    c_float,
    c_int,
    c_ubyte,
    c_uint,
    c_uint16,
    c_uint64,
    c_ulong,
    c_void_p,
    oledll,
    windll,
)
from uuid import UUID

import psutil

from cruzdiag.crash import log
from cruzdiag.model import Check, Context, Skipped, Step

SERVICES = ("AudioEndpointBuilder", "Audiosrv")  # The second one needs the first.
NOT_FOUND = 0x80070490  # What Windows answers when there is no default output.
RENDER, CAPTURE, ACTIVE = 0, 1, 1
IN_PROCESS = 1
# Kinds of device, with the numbers of Windows.
OUTPUTS = {
    1: "output_speakers",
    3: "output_headphones",
    5: "output_headphones",
    8: "output_digital",
    9: "output_display",
}
LINE_INPUTS = (2, 8)  # An input that is not a microphone.


class GUID(Structure):
    _fields_ = (("data", c_ubyte * 16),)


class PropertyKey(Structure):
    _fields_ = (("group", GUID), ("number", c_ulong))


class PropertyValue(Structure):
    _fields_ = (("kind", c_uint16), ("empty", c_uint16 * 3), ("value", c_uint64 * 2))


def _guid(text: str) -> GUID:
    return GUID.from_buffer_copy(UUID(text).bytes_le)


ENUMERATOR = _guid("bcde0395-e52f-467c-8e3d-c4579291692e")
I_ENUMERATOR = _guid("a95664d2-9614-4f35-a746-de8db63617e6")
I_VOLUME = _guid("5cdf2c82-841e-4546-9722-0cf74078229a")
FORM = PropertyKey(_guid("1da5d803-d492-4edd-8c23-e0c0ffee7f0e"), 0)
NUMBER = 19  # A property that holds a whole number.

# Position and arguments of every method that is used. None of them changes anything.
METHODS = {
    "EnumAudioEndpoints": (3, c_int, c_ulong, POINTER(c_void_p)),
    "GetDefaultAudioEndpoint": (4, c_int, c_int, POINTER(c_void_p)),
    "GetCount": (3, POINTER(c_uint)),
    "Item": (4, c_uint, POINTER(c_void_p)),
    "Activate": (3, POINTER(GUID), c_ulong, c_void_p, POINTER(c_void_p)),
    "OpenPropertyStore": (4, c_ulong, POINTER(c_void_p)),
    "GetValue": (5, POINTER(PropertyKey), POINTER(PropertyValue)),
    "GetMasterVolumeLevelScalar": (9, POINTER(c_float)),
    "GetMute": (15, POINTER(c_int)),
}


class _Windows:
    """Objects of Core Audio, released at the end."""

    METHODS = METHODS

    def __enter__(self) -> "_Windows":
        self._objects: list[c_void_p] = []
        # A thread that already chose another mode works too, but it is not ours to close.
        self._opened = windll.ole32.CoInitializeEx(None, 0) >= 0
        return self

    def __exit__(self, *error: object) -> None:
        for item in reversed(self._objects):
            WINFUNCTYPE(c_ulong)(2, "Release")(item)
        if self._opened:
            windll.ole32.CoUninitialize()

    def call(self, item: c_void_p, method: str, *values: object) -> None:
        position, *types = self.METHODS[method]
        WINFUNCTYPE(HRESULT, *types)(position, method)(item, *values)

    def get(self, item: c_void_p, method: str, *values: object) -> c_void_p:
        """Same as ``call``, for the methods that give another object."""
        found = c_void_p()
        self.call(item, method, *values, byref(found))
        self._objects.append(found)
        return found

    def enumerator(self) -> c_void_p:
        found = c_void_p()
        oledll.ole32.CoCreateInstance(
            byref(ENUMERATOR), None, IN_PROCESS, byref(I_ENUMERATOR), byref(found)
        )
        self._objects.append(found)
        return found

    def form(self, device: c_void_p) -> int:
        """Kind of device. -1 if Windows does not say it."""
        answer = PropertyValue()
        self.call(self.get(device, "OpenPropertyStore", 0), "GetValue", byref(FORM), byref(answer))
        return answer.value[0] & 0xFFFFFFFF if answer.kind == NUMBER else -1

    def forms(self, enumerator: c_void_p, flow: int) -> list[int]:
        devices, count = self.get(enumerator, "EnumAudioEndpoints", flow, ACTIVE), c_uint()
        self.call(devices, "GetCount", byref(count))
        return [self.form(self.get(devices, "Item", n)) for n in range(count.value)]

    def volume(self, device: c_void_p) -> dict:
        control = self.get(device, "Activate", byref(I_VOLUME), IN_PROCESS, None)
        level, muted = c_float(), c_int()
        self.call(control, "GetMasterVolumeLevelScalar", byref(level))
        self.call(control, "GetMute", byref(muted))
        return {"percent": round(level.value * 100), "muted": bool(muted.value)}


def ask_sound() -> dict:
    """The default output, how many devices there are, and the volume."""
    with _Windows() as windows:
        enumerator = windows.enumerator()
        try:
            device = windows.get(enumerator, "GetDefaultAudioEndpoint", RENDER, 0)
        except OSError as error:
            if (error.winerror or 0) & 0xFFFFFFFF != NOT_FOUND:
                raise
            return {"form": None}
        inputs = windows.forms(enumerator, CAPTURE)
        found = {
            "form": windows.form(device),
            "outputs": len(windows.forms(enumerator, RENDER)),
            "microphones": sum(form not in LINE_INPUTS for form in inputs),
            "volume": None,
        }
        try:
            found["volume"] = windows.volume(device)
        except OSError as error:  # The output is still known.
            log.warning("volume not read: %s", type(error).__name__)
        return found


def ask_service(name: str) -> tuple[str, str]:
    """State and startup type of a service."""
    service = psutil.win_service_get(name)
    return service.status(), service.start_type()


def _service(context: Context) -> str:
    """ "audio_running", "audio_stopped" or "audio_disabled". Empty if Windows does not say."""
    if "audio_service" not in context.facts:
        try:
            states = [ask_service(name) for name in SERVICES]
        except (psutil.Error, OSError) as error:
            log.warning("audio services not read: %s", type(error).__name__)
            states = []
        stopped = [start for state, start in states if state == "stopped"]
        if stopped:
            answer = "audio_disabled" if "disabled" in stopped else "audio_stopped"
        else:  # A service that is still starting is neither running nor stopped.
            running = states and all(state == "running" for state, _ in states)
            answer = "audio_running" if running else ""
        context.facts["audio_service"] = answer
    return context.facts["audio_service"]


def _sound(context: Context) -> dict:
    """Windows is asked once per scan, even if it fails."""
    if "sound" not in context.facts:
        try:
            context.facts["sound"] = ask_sound()
        except OSError as error:
            log.warning("sound not read: %s", type(error).__name__)
            context.facts["sound"] = None
    if context.facts["sound"] is None:
        raise Skipped("windows_no_answer")
    return context.facts["sound"]


def _service_failed(context: Context) -> bool:
    return _service(context) in ("audio_stopped", "audio_disabled")


def check_service(context: Context) -> Check:
    found = _service(context)
    if not found:
        raise Skipped("windows_no_answer")
    return Check("audio", found, "critical" if _service_failed(context) else "ok")


# These two say "not tested" themselves. With ``Step.layer``, a PC without sound would also
# stop the network checks of a scan that looks at everything.
def check_output(context: Context) -> Check:
    if _service_failed(context):
        return Check("audio_output", "earlier_failed", "not_tested")
    sound = _sound(context)
    if sound["form"] is None:
        return Check("audio_output", "output_none", "critical")
    values = {"outputs": sound["outputs"], "microphones": sound["microphones"]}
    return Check("audio_output", OUTPUTS.get(sound["form"], "output_other"), "ok", values)


def check_volume(context: Context) -> Check:
    if _service_failed(context) or _sound(context)["form"] is None:
        return Check("audio_volume", "earlier_failed", "not_tested")
    volume = _sound(context)["volume"]
    if volume is None or not 0 <= volume["percent"] <= 100:
        raise Skipped("windows_no_answer")
    values = {"n": volume["percent"]}
    if volume["muted"]:
        return Check("audio_volume", "volume_muted", "warning", values)
    return Check("audio_volume", "volume_level", "ok" if values["n"] else "warning", values)


STEPS = (
    Step("audio", check_service, seconds=0.3, limit=10),
    Step("audio_output", check_output, seconds=0.3, limit=10),
    Step("audio_volume", check_volume, seconds=0.3, limit=10),
)
