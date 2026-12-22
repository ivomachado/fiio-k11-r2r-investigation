"""Offline model only: map observed USB attenuation to K11 LO SE levels.

No hardware access, firmware generation, mute semantics, or sync-on-start logic.
"""

USB_MIN_DB = -63
USB_MAX_DB = 0
LO_MIN = 0
LO_MAX = 99


def lo_level_for_attenuation(db):
    """Round a whole-number attenuation in dB to the nearest LO SE level."""
    if not isinstance(db, int) or not USB_MIN_DB <= db <= USB_MAX_DB:
        raise ValueError("expected integer dB in the observed -63..0 range")
    numerator = (db - USB_MIN_DB) * (LO_MAX - LO_MIN)
    return LO_MIN + (numerator + 31) // 63


def macos_scalar_level_for_attenuation(db):
    """Experimental squared curve fitted to user-observed Mac slider points."""
    if not isinstance(db, int) or isinstance(db, bool) or not USB_MIN_DB <= db <= USB_MAX_DB:
        raise ValueError("expected integer dB in the observed -63..0 range")
    position = db - USB_MIN_DB
    return (position * position * 99 + 1984) // 3969
