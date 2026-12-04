"""Record a lesson on this Mac: your microphone and the call's sound, as two files that start at the same moment.

The call's sound comes from ScreenCaptureKit (everything the Mac plays except Panko itself, or one app's sound), the
microphone from AVFoundation. Both stamp their audio with the Mac's host clock, so each file is cut to start at the
same instant and `work add CALL --track ME` lines the words up. macOS asks once for each permission: Screen & System
Audio Recording, and Microphone, for the app Panko runs in (Terminal, say).

Needs macOS 13+ and `uv sync --extra record` (PyObjC). Recording your lessons needs your teacher's consent."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

AAC = 1633772320          # kAudioFormatMPEG4AAC ('aac ')
SILENT_DB = -55.0         # a track whose loudest moment is below this got no sound
GAP_SECS = 0.25           # missing audio longer than this is filled with silence when the recording stops
MIN_FREE_START = 1 << 30  # bytes free to start a recording (a lesson is ~1 MB a minute)
MIN_FREE = 300 << 20      # below this the recording stops itself, saved
MAX_MINUTES = 240         # a recording nobody stopped stops itself after this long
VIRTUAL = {int.from_bytes(b"virt", "big"), int.from_bytes(b"grup", "big")}   # Core Audio transport: virtual, aggregate
BUILT_IN = int.from_bytes(b"bltn", "big")


class RecordError(RuntimeError):
    pass


def missing() -> str:
    """Why recording can't work here, or '' when it can."""
    if sys.platform != "darwin":
        return "recording lessons works on a Mac (macOS 13 or later)"
    try:
        import AVFoundation  # noqa: F401
        import dispatch  # noqa: F401
        import ScreenCaptureKit  # noqa: F401
    except ImportError:
        return "recording needs PyObjC: `uv sync --extra record` (or `uv tool install 'pankohub[record]'`)"
    return ""


def _wait(start, what: str, secs: float = 15):
    """Call `start(done)` with a completion handler and wait for it: its arguments."""
    ev, box = threading.Event(), []

    def done(*a):
        box.extend(a)
        ev.set()
    start(done)
    if not ev.wait(secs):
        raise RecordError(f"macOS didn't answer in time ({what})")
    return box


def _host_now():
    import CoreMedia as CM
    return CM.CMClockGetTime(CM.CMClockGetHostTimeClock())


class _Track:
    """One AAC file written from sample buffers stamped with the host clock; buffers before `t0` are dropped.

    The writer closes up gaps (audio that never came: a capture macOS stopped, buffers it dropped), which would put
    everything after one out of line with the other track: `gaps` notes each as (file seconds, length), and
    `pad_gaps` puts silence back when the recording stops."""

    def __init__(self, path: Path, rate: int, channels: int):
        import AVFoundation as AV
        from Foundation import NSURL
        self.path, self.lock, self.t0, self.buffers, self.first = path, threading.Lock(), None, 0, None
        self.error: Exception | None = None
        self.gaps: list[tuple[float, float]] = []
        self.at = 0.0           # where the next sample belongs, in seconds from t0 (file time + the gaps so far)
        path.unlink(missing_ok=True)
        w, err = AV.AVAssetWriter.alloc().initWithURL_fileType_error_(NSURL.fileURLWithPath_(str(path)),
                                                                       AV.AVFileTypeAppleM4A, None)
        if w is None:
            raise RecordError(f"can't write {path}: {err}")
        inp = AV.AVAssetWriterInput.alloc().initWithMediaType_outputSettings_(
            AV.AVMediaTypeAudio, {AV.AVFormatIDKey: AAC, AV.AVSampleRateKey: rate, AV.AVNumberOfChannelsKey: channels,
                                  AV.AVEncoderBitRateKey: 64000 * channels})
        inp.setExpectsMediaDataInRealTime_(True)
        w.addInput_(inp)
        import CoreMedia as CM
        w.setMovieFragmentInterval_(CM.CMTimeMake(10, 1))    # written every 10 s: a crash or full disk keeps what's done
        self.writer, self.input = w, inp
        # PyObjC looks functions up lazily, and that fails on capture threads (KeyError): bind them here, up front
        import CoreMedia as CM
        self._valid, self._pts, self._cmp = (CM.CMSampleBufferIsValid, CM.CMSampleBufferGetPresentationTimeStamp,
                                             CM.CMTimeCompare)
        self._secs, self._dur = CM.CMTimeGetSeconds, CM.CMSampleBufferGetDuration

    def begin(self, t0):
        with self.lock:
            self.t0 = t0
            self.writer.startWriting()
            self.writer.startSessionAtSourceTime_(t0)

    def add(self, buf):
        try:
            self._add(buf)
        except Exception as e:      # an exception on a capture thread would end the whole program
            self.error = e

    def _add(self, buf):
        if not self._valid(buf):
            return
        pts = self._pts(buf)
        if self.first is None:
            self.first = pts
        with self.lock:
            if self.t0 is None or self._cmp(pts, self.t0) < 0 or self.input is None:
                return
            if self.input.isReadyForMoreMediaData():
                start = self._secs(pts) - self._secs(self.t0)
                if start - self.at > GAP_SECS:
                    self.gaps.append((round(self.at - sum(g for _, g in self.gaps), 3), round(start - self.at, 3)))
                    self.at = start
                self.input.appendSampleBuffer_(buf)
                self.buffers += 1
                self.at += max(self._secs(self._dur(buf)), 0.0)

    def finish(self):
        with self.lock:
            inp, self.input = self.input, None
            if self.t0 is None:
                return
        inp.markAsFinished()
        _wait(self.writer.finishWritingWithCompletionHandler_, "saving " + self.path.name)
        if self.writer.status() != 2:       # AVAssetWriterStatusCompleted
            raise RecordError(f"{self.path.name} wasn't saved: {self.writer.error()}")


def _mic_device(name: str = ""):
    import AVFoundation as AV
    if name:
        for d in AV.AVCaptureDevice.devicesWithMediaType_(AV.AVMediaTypeAudio):
            if name.lower() in str(d.localizedName()).lower():
                return d
        raise RecordError(f"no microphone called {name!r} (have: {', '.join(mics())})")
    # the default input, unless it's a virtual device (Background Music, Teams, Steam…: silent here); then a real one,
    # a headset or USB mic before the Mac's own
    real = [d for d in AV.AVCaptureDevice.devicesWithMediaType_(AV.AVMediaTypeAudio) if d.transportType() not in VIRTUAL]
    d = AV.AVCaptureDevice.defaultDeviceWithMediaType_(AV.AVMediaTypeAudio)
    if d is not None and d.transportType() not in VIRTUAL:
        return d
    if not real:
        raise RecordError("this Mac has no microphone (only virtual inputs)")
    return sorted(real, key=lambda d: d.transportType() == BUILT_IN)[0]


def mics() -> list[str]:
    """The microphones, without the virtual inputs (silent here)."""
    import AVFoundation as AV
    return [str(d.localizedName()) for d in AV.AVCaptureDevice.devicesWithMediaType_(AV.AVMediaTypeAudio)
            if d.transportType() not in VIRTUAL]


def _mic_allowed():
    import AVFoundation as AV
    st = AV.AVCaptureDevice.authorizationStatusForMediaType_(AV.AVMediaTypeAudio)
    if st == 0:     # not asked yet: macOS shows its dialog
        ok = _wait(lambda h: AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(AV.AVMediaTypeAudio, h),
                   "microphone permission", 120)
        st = 3 if ok and ok[0] else 2
    if st != 3:
        raise RecordError("macOS doesn't let this app use the microphone: System Settings → Privacy & Security → "
                          "Microphone, turn on the app you run Panko in, then start it again")


def _content():
    import ScreenCaptureKit as SCK
    content, err = (_wait(SCK.SCShareableContent.getShareableContentWithCompletionHandler_, "screen content") + [None])[:2]
    if content is None:
        raise RecordError("macOS doesn't let this app record the call's sound: System Settings → Privacy & Security "
                          "→ Screen & System Audio Recording, turn on the app you run Panko in (Terminal, say), then "
                          "quit and reopen it")
    return content


def apps() -> list[str]:
    """Apps that are open, for --app."""
    return sorted({str(a.applicationName()) for a in _content().applications() if a.applicationName()})


class Recorder:
    """`start()`, then `stop()` → {"call", "me", "seconds", "silent": [names of tracks that got no sound]}."""

    def __init__(self, folder: Path, app: str = "", mic: str = "", max_minutes: float = MAX_MINUTES):
        why = missing()
        if why:
            raise RecordError(why)
        self.folder, self.app, self.mic_name, self.max_minutes = Path(folder), app, mic, max_minutes
        self.started_at: float | None = None
        self.stream = self.session = None
        self.ended = ""                     # why it stopped itself (disk, time): the caller then calls stop()
        self.done = threading.Event()       # set with `ended`
        self.call_stops: list[str] = []     # times macOS stopped the call's capture (it's started again)

    @property
    def seconds(self) -> float:
        return time.time() - self.started_at if self.started_at else 0.0

    def start(self) -> None:
        import AVFoundation as AV
        import CoreMedia as CM
        import dispatch
        import objc
        import ScreenCaptureKit as SCK
        from Foundation import NSObject

        _mic_allowed()
        content = _content()
        self.folder.mkdir(parents=True, exist_ok=True)
        if free_space(self.folder) < MIN_FREE_START:
            raise RecordError(f"not enough room to record: {free_space(self.folder) >> 20} MB free on the disk with "
                              f"{self.folder} (set [record] dir to another disk)")
        self.call = _Track(self.folder / "call.m4a", 48000, 2)
        self.me = _Track(self.folder / "me.m4a", 48000, 1)

        # the call: all the Mac's sound except Panko's own, or one app's
        display = content.displays()[0]
        if self.app:
            want = [a for a in content.applications() if self.app.lower() in str(a.applicationName() or "").lower()]
            if not want:
                raise RecordError(f"no open app called {self.app!r} (open: {', '.join(apps())})")
            flt = SCK.SCContentFilter.alloc().initWithDisplay_includingApplications_exceptingWindows_(display, want, [])
        else:
            flt = SCK.SCContentFilter.alloc().initWithDisplay_excludingWindows_(display, [])
        cfg = SCK.SCStreamConfiguration.alloc().init()
        cfg.setCapturesAudio_(True)
        cfg.setExcludesCurrentProcessAudio_(True)
        cfg.setSampleRate_(48000)
        cfg.setChannelCount_(2)
        cfg.setWidth_(2)
        cfg.setHeight_(2)
        cfg.setMinimumFrameInterval_(CM.CMTimeMake(1, 1))
        call = self.call

        class CallOut(NSObject, protocols=[objc.protocolNamed("SCStreamOutput")]):
            def stream_didOutputSampleBuffer_ofType_(self, stream, buf, kind):
                if kind == SCK.SCStreamOutputTypeAudio:
                    call.add(buf)

        rec = self

        class CallStopped(NSObject, protocols=[objc.protocolNamed("SCStreamDelegate")]):
            def stream_didStopWithError_(self, stream, error):
                rec.call_stops.append(datetime.now().strftime("%H:%M:%S"))
                threading.Thread(target=rec._restart_call, daemon=True).start()

        self._call_out, self._call_delegate = CallOut.alloc().init(), CallStopped.alloc().init()
        self._filter, self._cfg = flt, cfg
        self.stream = self._new_stream()

        # the microphone
        me = self.me

        class MicOut(NSObject, protocols=[objc.protocolNamed("AVCaptureAudioDataOutputSampleBufferDelegate")]):
            def captureOutput_didOutputSampleBuffer_fromConnection_(self, output, buf, conn):
                me.add(buf)

        dev = _mic_device(self.mic_name)
        self.mic_used = str(dev.localizedName())
        mic_in, err = AV.AVCaptureDeviceInput.deviceInputWithDevice_error_(dev, None)
        if mic_in is None:
            raise RecordError(f"can't open the microphone: {err}")
        self.session = AV.AVCaptureSession.alloc().init()
        self.session.addInput_(mic_in)
        out = AV.AVCaptureAudioDataOutput.alloc().init()
        self._mic_out = MicOut.alloc().init()
        self._queue = dispatch.dispatch_queue_create(b"panko.record.mic", None)
        out.setSampleBufferDelegate_queue_(self._mic_out, self._queue)
        self.session.addOutput_(out)

        err = _wait(self.stream.startCaptureWithCompletionHandler_, "starting the call capture")
        if err and err[0] is not None:
            raise RecordError(f"can't capture the call's sound: {err[0]}")
        self.session.startRunning()
        # the call's capture stops when the display sleeps: keep it awake while recording
        self._awake = subprocess.Popen(["caffeinate", "-dims", "-w", str(os.getpid())])
        t0 = _host_now()        # both files start here
        self.call.begin(t0)
        self.me.begin(t0)
        self.started_at = time.time()
        threading.Thread(target=self._watch, daemon=True).start()

    def _new_stream(self):
        import ScreenCaptureKit as SCK
        st = SCK.SCStream.alloc().initWithFilter_configuration_delegate_(self._filter, self._cfg, self._call_delegate)
        ok, err = st.addStreamOutput_type_sampleHandlerQueue_error_(self._call_out, SCK.SCStreamOutputTypeAudio, None,
                                                                    None)
        if not ok:
            raise RecordError(f"can't capture the call's sound: {err}")
        return st

    def _restart_call(self):
        """macOS stopped the call's capture (the screen locked, say): start it again until it works or we stop. The
        missing stretch becomes silence, so the two files stay in line."""
        while self.started_at and not self.done.is_set():
            try:
                st = self._new_stream()
                err = _wait(st.startCaptureWithCompletionHandler_, "starting the call capture again")
                if not (err and err[0] is not None):
                    self.stream = st
                    return
            except RecordError:
                pass
            time.sleep(5)

    def _watch(self):
        """Stop by itself, saved, when the disk is nearly full or nobody stopped it for hours."""
        while self.started_at and not self.done.is_set():
            if free_space(self.folder) < MIN_FREE:
                self.ended = "the disk is almost full"
            elif self.max_minutes and self.seconds > self.max_minutes * 60:
                self.ended = f"it ran for {self.max_minutes:g} minutes"
            if self.ended:
                self.done.set()
                return
            time.sleep(5)

    def stop(self) -> dict:
        self.done.set()
        if self.session is not None:
            self.session.stopRunning()
        if self.stream is not None:
            _wait(self.stream.stopCaptureWithCompletionHandler_, "stopping the call capture")
        if getattr(self, "_awake", None):
            self._awake.terminate()
        secs = self.seconds
        self.call.finish()
        self.me.finish()
        self.started_at = None
        gaps = {}
        for name, t in (("call", self.call), ("me", self.me)):
            if t.gaps:
                pad_gaps(t.path, t.gaps)
                gaps[name] = t.gaps
        silent = [name for name, t in (("call", self.call), ("me", self.me)) if loudest(t.path) < SILENT_DB]
        return {"call": str(self.call.path), "me": str(self.me.path), "seconds": round(secs, 1), "silent": silent,
                "mic": getattr(self, "mic_used", ""), "gaps": gaps, "call_stops": self.call_stops,
                "ended": self.ended}


def free_space(folder: Path) -> int:
    import shutil
    p = Path(folder)
    while not p.exists():
        p = p.parent
    return shutil.disk_usage(p).free


def pad_gaps(path: Path, gaps: list[tuple[float, float]]) -> None:
    """Put silence back where audio was missing: `gaps` = (seconds into the file, length). Rewrites the file (ffmpeg)."""
    parts, chains, t = [], [], 0.0
    for i, (at, length) in enumerate(gaps):
        chains.append(f"[0:a]atrim={t}:{at},asetpts=PTS-STARTPTS[a{i}]")
        chains.append(f"aevalsrc=0:d={length}:s=48000:c=stereo[s{i}]")
        parts += [f"[a{i}]", f"[s{i}]"]
        t = at
    chains.append(f"[0:a]atrim=start={t},asetpts=PTS-STARTPTS[end]")
    parts.append("[end]")
    graph = ";".join(chains) + ";" + "".join(f"{x}aformat=sample_rates=48000:channel_layouts=stereo[f{i}];"
                                             for i, x in enumerate(parts))
    graph += "".join(f"[f{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]"
    tmp = path.with_suffix(".padded.m4a")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path), "-filter_complex", graph,
                    "-map", "[out]", "-c:a", "aac", "-b:a", "128k", str(tmp)], check=True)
    tmp.replace(path)


def loudest(path: Path) -> float:
    """The loudest moment of a file in dB (ffmpeg); -inf when it's missing or silent."""
    if not path.exists() or path.stat().st_size == 0:
        return float("-inf")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null",
                        "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in r.stderr.splitlines():
        if "max_volume:" in line:
            try:
                return float(line.split("max_volume:")[1].split()[0])
            except ValueError:
                pass
    return float("-inf")


def folder_for(when: datetime | None = None) -> Path:
    """`[record] dir` (an external disk, say) or data/recordings, then a folder per recording."""
    from panko.config import ROOT, settings
    d = settings().get("record", {}).get("dir")
    base = Path(d).expanduser() if d else ROOT / "data" / "recordings"
    return base / (when or datetime.now()).strftime("%Y-%m-%d-%H%M")


def add_as_source(out: dict, when: datetime, title: str = "", speakers: tuple[str, str] = ("teacher", "me")) -> dict:
    """The two files of `Recorder.stop()` as a lesson source: the call's track is the teacher, the other is you (never
    used for clips)."""
    from panko import work
    taken, base = work.sources(), work.slug(f"lesson-{when:%Y-%m-%d-%H%M}")
    sid = next(c for c in [base, *(f"{base}-{i}" for i in range(2, 100))] if c not in taken)
    return work.add_source(out["call"], "lesson", title or f"Lesson {when:%Y-%m-%d %H:%M}", sid, f"{when:%Y-%m-%d}", 90,
                           tracks=[out["me"]], speakers=list(speakers), learner=speakers[1])
