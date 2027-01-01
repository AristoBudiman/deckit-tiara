"""Volume, mikrofon, volume per aplikasi, dan pilihan speaker lewat Core Audio.
Semua panggilan COM ada di satu thread khusus."""
import sys
from concurrent.futures import ThreadPoolExecutor

sys.coinit_flags = 0  # MTA, harus diset sebelum comtypes diimpor

_pool = ThreadPoolExecutor(1, thread_name_prefix="audio")
STEP = 0.04
RENDER, CAPTURE, MULTIMEDIA, ACTIVE, EXPIRED = 0, 1, 1, 1, 2


class _Audio:
    def __init__(self):
        self.meter = None
        self.enumerator = None
        self.names = {}  # nama perangkat lambat dibaca, jadi diingat

    @staticmethod
    def _activate(device, iid):
        import comtypes
        return device.Activate(iid._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(iid)

    def _devices(self):
        if self.enumerator is None:
            from pycaw.pycaw import AudioUtilities
            self.enumerator = AudioUtilities.GetDeviceEnumerator()
        return self.enumerator

    def _device(self, mic=False):
        # AudioUtilities.GetSpeakers() membaca semua properti perangkat dan butuh sekitar 80 ms, jadi tidak dipakai.
        import comtypes
        try:
            return self._devices().GetDefaultAudioEndpoint(CAPTURE if mic else RENDER, MULTIMEDIA)
        except comtypes.COMError:
            raise OSError("Mikrofon tidak ditemukan" if mic else "Perangkat audio tidak ditemukan") from None

    def _endpoint(self, mic=False):
        from pycaw.pycaw import IAudioEndpointVolume
        return self._activate(self._device(mic), IAudioEndpointVolume)

    def state(self):
        from pycaw.pycaw import IAudioMeterInformation
        out = {"volume": None, "muted": False, "mic_muted": None}
        try:
            device = self._device()
            # Ambil ulang meter di sini supaya ikut saat perangkat output diganti.
            self.meter = self._activate(device, IAudioMeterInformation)
            ep = self._endpoint()
            out["volume"] = round(ep.GetMasterVolumeLevelScalar() * 100)
            out["muted"] = bool(ep.GetMute())
        except Exception:
            self.meter = None
        try:
            out["mic_muted"] = bool(self._endpoint(mic=True).GetMute())
        except Exception:
            pass
        return out

    def level(self):
        try:
            return round(self.meter.GetPeakValue(), 2) if self.meter else 0.0
        except Exception:
            self.meter = None
            return 0.0

    def set_volume(self, percent):
        ep = self._endpoint()
        ep.SetMasterVolumeLevelScalar(max(0.0, min(1.0, percent / 100)), None)
        if percent > 0 and ep.GetMute():
            ep.SetMute(0, None)

    def command(self, cmd):
        ep = self._endpoint()
        if cmd == "mute":
            muted = not ep.GetMute()
            ep.SetMute(int(muted), None)
            return "Suara dimatikan" if muted else "Suara dinyalakan"
        now = ep.GetMasterVolumeLevelScalar()
        target = max(0.0, min(1.0, now + (STEP if cmd == "up" else -STEP)))
        ep.SetMasterVolumeLevelScalar(target, None)
        return f"Volume {round(target * 100)}%"

    def toggle_mic(self):
        ep = self._endpoint(mic=True)
        muted = not ep.GetMute()
        ep.SetMute(int(muted), None)
        return "Mikrofon dimatikan" if muted else "Mikrofon menyala"

    # --- volume per aplikasi, sama seperti Volume Mixer Windows ---
    def _sessions(self):
        from pycaw.pycaw import IAudioSessionControl2, IAudioSessionManager2, ISimpleAudioVolume
        found = self._activate(self._device(), IAudioSessionManager2).GetSessionEnumerator()
        for i in range(found.GetCount()):
            control = found.GetSession(i).QueryInterface(IAudioSessionControl2)
            pid = control.GetProcessId()
            if pid and control.GetState() != EXPIRED:
                yield pid, control.QueryInterface(ISimpleAudioVolume)

    def sessions(self):
        """[(pid, volume 0-100, bisu)]"""
        return [(pid, round(v.GetMasterVolume() * 100), bool(v.GetMute())) for pid, v in self._sessions()]

    def set_session(self, pids, percent=None, muted=None):
        for pid, volume in self._sessions():
            if pid not in pids:
                continue
            if percent is not None:
                volume.SetMasterVolume(max(0.0, min(1.0, percent / 100)), None)
                muted = False if percent > 0 else muted
            if muted is not None:
                volume.SetMute(int(muted), None)

    # --- speaker dan headset ---
    def outputs(self):
        """[{id, name, on}] perangkat suara yang sedang tersambung."""
        from pycaw.pycaw import AudioUtilities
        now, found = self._device().GetId(), self._devices().EnumAudioEndpoints(RENDER, ACTIVE)
        out = []
        for i in range(found.GetCount()):
            device = found.Item(i)
            key = device.GetId()
            if key not in self.names:
                self.names[key] = AudioUtilities.CreateDevice(device).FriendlyName or "Speaker"
            out.append({"id": key, "name": self.names[key], "on": key == now})
        return out

    def set_output(self, key=""):
        """Pindah ke perangkat tertentu, atau ke perangkat berikutnya kalau kosong."""
        from pycaw.pycaw import AudioUtilities, ERole
        all_ = self.outputs()
        if key:
            goal = next((d for d in all_ if d["id"] == key), None)
            if not goal:
                raise OSError("Speaker atau headset itu sedang tidak tersambung")
        else:
            if len(all_) < 2:
                raise OSError("Hanya ada satu speaker yang tersambung")
            goal = all_[(next((i for i, d in enumerate(all_) if d["on"]), -1) + 1) % len(all_)]
        AudioUtilities.SetDefaultDevice(goal["id"], [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
        return goal["name"]


_audio = _Audio()


def call(name, *args):
    """Jalankan metode di thread audio, mengembalikan Future."""
    def run():
        import comtypes
        try:
            return getattr(_audio, name)(*args)
        except comtypes.COMError as e:
            _audio.enumerator = None  # layanan audio Windows mungkin baru dimulai ulang
            raise OSError(e.text or "Windows menolak perintah suara") from None
    return _pool.submit(run)
