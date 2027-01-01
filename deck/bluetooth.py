"""Saklar Bluetooth lewat Windows Radio API."""
from winrt.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

_radio = None


async def _get():
    global _radio
    if _radio is None:
        for r in await Radio.get_radios_async():
            if r.kind == RadioKind.BLUETOOTH:
                _radio = r
    return _radio


async def is_on():
    """True, False, atau None kalau laptop tidak punya Bluetooth."""
    global _radio
    try:
        radio = await _get()
        return None if radio is None else radio.state == RadioState.ON
    except OSError:
        _radio = None  # perangkat berubah, cari ulang nanti
        return None


async def toggle():
    radio = await _get()
    if radio is None:
        raise OSError("Bluetooth tidak ditemukan")
    turn_on = radio.state != RadioState.ON
    if await radio.set_state_async(RadioState.ON if turn_on else RadioState.OFF) != RadioAccessStatus.ALLOWED:
        raise OSError("Windows menolak mengubah Bluetooth")
    return "Bluetooth menyala" if turn_on else "Bluetooth mati"
