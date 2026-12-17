"""Muting the Mac's microphone (the default input device), through Core Audio.

AppleScript can only turn the input volume down to 0, which forgets what it was.
"""

import ctypes

_core_audio = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")

_SYSTEM_OBJECT = 1  # kAudioObjectSystemObject
_UNKNOWN_DEVICE = 0  # kAudioObjectUnknown: there's no microphone


class _Address(ctypes.Structure):
    """AudioObjectPropertyAddress: which property of an audio object."""

    _fields_ = (
        ("selector", ctypes.c_uint32),
        ("scope", ctypes.c_uint32),
        ("element", ctypes.c_uint32),
    )


def _address(selector: bytes, scope: bytes) -> _Address:
    """From four-character codes, like Core Audio's own constants."""
    return _Address(int.from_bytes(selector, "big"), int.from_bytes(scope, "big"), 0)


_DEFAULT_INPUT = _address(b"dIn ", b"glob")  # kAudioHardwarePropertyDefaultInputDevice
_MUTE = _address(b"mute", b"inpt")  # kAudioDevicePropertyMute


def _get(audio_object: int, address: _Address) -> int | None:
    """A property that's a 32-bit number, as both of ours are. None if the object has no such
    property."""
    value = ctypes.c_uint32()
    size = ctypes.c_uint32(ctypes.sizeof(value))
    error = _core_audio.AudioObjectGetPropertyData(
        ctypes.c_uint32(audio_object),
        ctypes.byref(address),
        ctypes.c_uint32(0),
        None,
        ctypes.byref(size),
        ctypes.byref(value),
    )
    return None if error else value.value


def is_muted() -> bool | None:
    """None if there's no microphone, or it can't be muted."""
    device = _get(_SYSTEM_OBJECT, _DEFAULT_INPUT) or _UNKNOWN_DEVICE
    muted = _get(device, _MUTE)
    return None if muted is None else bool(muted)


def set_muted(muted: bool) -> bool:
    """Returns whether it worked."""
    device = _get(_SYSTEM_OBJECT, _DEFAULT_INPUT) or _UNKNOWN_DEVICE
    value = ctypes.c_uint32(muted)
    error = _core_audio.AudioObjectSetPropertyData(
        ctypes.c_uint32(device),
        ctypes.byref(_MUTE),
        ctypes.c_uint32(0),
        None,
        ctypes.c_uint32(ctypes.sizeof(value)),
        ctypes.byref(value),
    )
    return error == 0
