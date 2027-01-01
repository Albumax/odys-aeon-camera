#!/usr/bin/python3
"""Camera for the two GC2035 of the tablet: live picture, photo (1600x1200), video with sound (800x600, MJPEG in MKV: VP8 and H.264 managed only 5-6 pictures per second), rear/front.
Files go to Resimler/Kamera, on the tablet or on the SD card."""
import glob, json, os, shutil, subprocess, time
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); gi.require_version("Gst", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gst, Gtk
Gst.init(None)
PARAM = "/sys/module/gc2035/parameters/camera"; SENSOR, PORT = "gc2035 3-003c", "rkcif-dvp0"
SMALL, BIG = (800, 600), (1600, 1200)

PICTURES = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.expanduser("~/Resimler")
CONF = os.path.expanduser("~/.config/aeon-kamera.json"); RESERVE = 200 << 20      # never fill a disk completely

class Card:
    """The SD card: found, mounted when it is needed, unmounted at the end (it can then be pulled out)."""
    mine = None
    @staticmethod
    def find():
        try: d = json.loads(subprocess.run(["lsblk", "-J", "-p", "-o", "NAME,FSTYPE,MOUNTPOINT"], capture_output=True, text=True, timeout=5).stdout)["blockdevices"]
        except (OSError, ValueError, KeyError, subprocess.SubprocessError): return None
        for b in d:
            if b["name"].startswith("/dev/mmcblk") and "boot" not in b["name"]:
                for c in b.get("children") or [b]:
                    if c["fstype"] and c["fstype"] != "swap" and c["mountpoint"] != "/": return c["name"], c["mountpoint"]
        return None
    @classmethod
    def folder(s):
        """Folder on the card, or None when there is no usable card."""
        f = s.find()
        if not f: return None
        dev, mnt = f
        if not mnt:
            try: subprocess.run(["udisksctl", "mount", "--no-user-interaction", "-b", dev], capture_output=True, timeout=20)
            except (OSError, subprocess.SubprocessError): return None
            mnt = (s.find() or (0, None))[1]; s.mine = dev if mnt else None
        if not mnt: return None
        own = mnt + PICTURES      # a card with our own Linux on it: the same place in its home folder
        d = os.path.join(own if os.path.isdir(own) else os.path.join(mnt, "DCIM"), "Kamera")
        try: os.makedirs(d, exist_ok=True)
        except OSError: return None
        return d if os.access(d, os.W_OK) else None
    @classmethod
    def release(s):
        if s.mine: subprocess.run(["udisksctl", "unmount", "--no-user-interaction", "-b", s.mine], capture_output=True, timeout=30); s.mine = None

def mc(*a): return subprocess.run(["media-ctl", *a], capture_output=True, text=True, timeout=5)

class Camera:
    def __init__(s):
        s.media = next((m for m in sorted(glob.glob("/dev/media*")) if "rockchip-cif" in mc("-d", m, "-p").stdout), None)
        s.video = mc("-d", s.media, "-e", PORT + "-id0").stdout.strip() if s.media else ""
        s.pipe = None
    def start(s, cam, size, tail, target=None):
        """Which sensor and size, then a running pipeline; the sink is called "son"."""
        s.stop(); w, h = size
        with open(PARAM, "w") as f: f.write(str(cam))
        for e in (SENSOR, PORT):
            r = mc("-d", s.media, "-V", '"%s":0[fmt:UYVY8_2X8/%dx%d field:none]' % (e, w, h))
            if r.returncode: raise OSError("kamera ayarlanamadı")
        s.pipe = Gst.parse_launch("v4l2src device=%s ! video/x-raw,format=NV12,width=%d,height=%d ! %s" % (s.video, w, h, tail))
        if target: s.pipe.get_by_name("f").set_property("location", target)
        sink = s.pipe.get_by_name("son"); s.pipe.set_state(Gst.State.PLAYING); return sink
    def stop(s):
        if s.pipe: s.pipe.set_state(Gst.State.NULL); s.pipe = None

class Window(Gtk.ApplicationWindow):
    def __init__(s, app):
        super().__init__(application=app, title="Kamera"); s.set_default_size(900, 680); s.set_icon_name("camera-photo")
        css = Gtk.CssProvider(); css.load_from_data(b".cek{min-width:72px;min-height:72px;border-radius:40px;background:#fff;color:#222} .yan{min-width:56px;min-height:56px;border-radius:30px} .kay{color:#d22} .not{background:rgba(0,0,0,.6);color:#fff;padding:8px 16px;border-radius:16px}")
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 600)
        s.cam, s.frame, s.busy, s.last, s.timer, s.run = 0, None, False, None, 0, 0; s.rec = None; s.closing = False
        try: s.card = bool(json.load(open(CONF)).get("sd"))
        except (OSError, ValueError, AttributeError): s.card = False
        s.area = Gtk.DrawingArea(); s.area.connect("draw", s.draw)
        s.note = Gtk.Label(no_show_all=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.START, margin_top=16); s.note.get_style_context().add_class("not")
        bar = Gtk.Box(spacing=28, halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=18)
        s.buttons = []
        for icon, cls, tip, f in (("folder-pictures-symbolic", "yan", "Fotoğrafları aç", s.open), ("camera-photo-symbolic", "cek", "Fotoğraf çek", s.photo), ("media-record-symbolic", "cek", "Video kaydet", s.video), ("object-flip-horizontal-symbolic", "yan", "Ön/arka kamera", s.turn), ("drive-harddisk-symbolic", "yan", "Kayıt yeri", s.place)):
            b = Gtk.Button(image=Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DND), tooltip_text=tip, valign=Gtk.Align.CENTER); b.get_style_context().add_class(cls); b.connect("clicked", f); bar.add(b); s.buttons.append(b)
        s.buttons[2].get_style_context().add_class("kay"); s.place_icon(); o = Gtk.Overlay(); o.add(s.area); o.add_overlay(s.note); o.add_overlay(bar); s.add(o); s.show_all()
        s.connect("delete-event", s.close_it); s.connect("destroy", lambda *_: (s.c.stop(), Card.release())); s.c = Camera()
        if not s.c.video or not os.path.exists(PARAM): s.say("Kamera bulunamadı", 0); [b.set_sensitive(False) for b in s.buttons[1:4]]
        else: s.connect("window-state-event", s.state); s.live()
    def say(s, t, sec=3):
        if s.timer: GLib.source_remove(s.timer); s.timer = 0
        s.note.set_text(t); s.note.set_visible(bool(t))
        if t and sec: s.timer = GLib.timeout_add_seconds(sec, s.quiet)
    def quiet(s): s.timer = 0; s.note.hide(); return False
    def state(s, w, e):      # minimised: sensor asleep
        if e.changed_mask & Gdk.WindowState.ICONIFIED and not s.busy and not s.rec:
            if e.new_window_state & Gdk.WindowState.ICONIFIED: s.run += 1; s.c.stop()
            else: s.live()
    def live(s):
        s.frame = None; s.run += 1; run = s.run
        try: sink = s.c.start(s.cam, SMALL, "videoconvert n-threads=2 ! video/x-raw,format=RGB ! appsink name=son emit-signals=true max-buffers=1 drop=true sync=false")
        except (OSError, GLib.Error, subprocess.SubprocessError): s.say("Kamera açılamadı (başka bir program kullanıyor olabilir)", 0); return
        sink.connect("new-sample", s.sample, run)
        GLib.timeout_add_seconds(6, lambda: s.run == run and s.frame is None and s.say("Kameradan görüntü gelmiyor", 0) and False)
    def sample(s, sink, run):      # GStreamer's thread: copy, then hand over to GTK
        b = sink.emit("pull-sample").get_buffer(); d = b.extract_dup(0, b.get_size()); GLib.idle_add(s.show_frame, d, run); return Gst.FlowReturn.OK
    def show_frame(s, d, run):
        w, h = (400, 300) if s.rec else SMALL      # small picture while recording: the processor is needed for the video
        if run == s.run and len(d) >= w * h * 3:
            p = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(d), GdkPixbuf.Colorspace.RGB, False, 8, w, h, len(d) // h)
            s.frame = p.flip(True) if s.cam else p; s.area.queue_draw()      # front: like a mirror
        return False
    def draw(s, a, cr):
        cr.set_source_rgb(0, 0, 0); cr.paint()
        if s.frame:
            W, H = a.get_allocated_width(), a.get_allocated_height(); w, h = s.frame.get_width(), s.frame.get_height(); k = min(W / w, H / h)
            cr.translate((W - w * k) / 2, (H - h * k) / 2); cr.scale(k, k); Gdk.cairo_set_source_pixbuf(cr, s.frame, 0, 0); cr.get_source().set_filter(0 if s.rec else 1); cr.paint()
    def lock(s, on): s.busy = on; [b.set_sensitive(not on) for b in s.buttons[1:]]
    def turn(s, *_): s.cam ^= 1; s.live(); s.say("Ön kamera" if s.cam else "Arka kamera", 2)
    def photo(s, *_):
        s.lock(True); s.say("Çekiliyor, sabit tut…", 0); s.run += 1; run = s.run; s.count = 0
        try: sink = s.c.start(s.cam, BIG, "queue max-size-buffers=1 leaky=downstream ! appsink name=son emit-signals=true max-buffers=1 drop=true sync=false")
        except (OSError, GLib.Error, subprocess.SubprocessError): s.done(None, run); return
        sink.connect("new-sample", s.big, run); GLib.timeout_add_seconds(12, s.done, None, run)
    def big(s, sink, run):      # the sensor starts anew: the first frames are for exposure and white balance
        x = sink.emit("pull-sample"); s.count += 1
        if s.count == 12: GLib.idle_add(s.done, x, run)
        return Gst.FlowReturn.OK
    def done(s, x, run):
        if run != s.run: return False
        s.run += 1; s.c.stop(); ok = False
        if x:
            d, where = s.folder()
            n = os.path.join(d, time.strftime("%Y-%m-%d_%H-%M-%S.jpg"))
            p = Gst.parse_launch("appsrc name=a format=time ! jpegenc quality=92 ! filesink name=f"); p.get_by_name("f").set_property("location", n); a = p.get_by_name("a"); a.set_property("caps", x.get_caps())
            p.set_state(Gst.State.PLAYING); a.emit("push-buffer", x.get_buffer().copy_deep()); a.emit("end-of-stream")
            m = p.get_bus().timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR); ok = bool(m) and m.type == Gst.MessageType.EOS; p.set_state(Gst.State.NULL)
            ok = ok and s.safe(n)
            if ok: s.last = n
        s.lock(False); s.live(); s.say("Kaydedildi: " + where if ok else "Fotoğraf çekilemedi"); return False
    def place_icon(s): s.buttons[4].set_image(Gtk.Image.new_from_icon_name("media-flash-symbolic" if s.card else "drive-harddisk-symbolic", Gtk.IconSize.DND))
    def place(s, *_):
        if not s.card and not Card.folder(): s.say("SD kart yok ya da yazılamıyor"); return
        s.card = not s.card; s.place_icon(); s.say("Kayıt yeri: " + ("SD kart" if s.card else "tablet"))
        if not s.card: Card.release()
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        with open(CONF, "w") as f: json.dump({"sd": s.card}, f)
    def folder(s):
        """Where to save now. Card gone or full: the tablet."""
        d = Card.folder() if s.card else None
        if d and shutil.disk_usage(d).free > RESERVE: return d, "SD kart"
        h = os.path.join(PICTURES, "Kamera"); os.makedirs(h, exist_ok=True); return h, "tablet (SD kart yok ya da dolu)" if s.card else "tablet"
    def safe(s, n):      # really on the disk, also if the card is pulled out now
        try:
            with open(n, "rb") as f: os.fsync(f.fileno())
            return os.path.getsize(n) > 1000
        except OSError: return False
    def video(s, *_):
        if s.rec: s.finish(); return
        d, where = s.folder()
        if shutil.disk_usage(d).free < RESERVE: s.say("Yer kalmadı"); return
        s.record(os.path.join(d, time.strftime("%Y-%m-%d_%H-%M-%S.mkv")), where, True)
    def record(s, n, where, sound):
        s.frame = None; s.run += 1; run = s.run
        tail = ("tee name=t ! queue max-size-buffers=1 leaky=downstream ! videoscale method=nearest-neighbour ! video/x-raw,width=400,height=300 ! videoconvert ! video/x-raw,format=RGB ! appsink name=son emit-signals=true max-buffers=1 drop=true sync=false "
                "t. ! videoconvert ! video/x-raw,format=I420 ! queue max-size-buffers=20 max-size-bytes=0 max-size-time=0 ! jpegenc quality=82 idct-method=ifast ! queue ! matroskamux name=m ! filesink name=f ")
        if sound: tail += "pulsesrc ! audio/x-raw,rate=48000,channels=1 ! queue max-size-time=3000000000 max-size-buffers=0 max-size-bytes=0 ! audioconvert ! audioamplify amplification=4 ! audioconvert ! opusenc bitrate=64000 ! queue ! m."
        try:
            sink = s.c.start(s.cam, SMALL, tail, n)
        except (OSError, GLib.Error, subprocess.SubprocessError): s.say("Video başlatılamadı"); s.live(); return
        s.rec = {"file": n, "where": where, "sound": sound, "start": time.monotonic(), "end": 0}
        sink.connect("new-sample", s.sample, run); bus = s.c.pipe.get_bus(); bus.add_signal_watch(); bus.connect("message", s.message, run)
        for b in (1, 3, 4): s.buttons[b].set_sensitive(False)
        s.buttons[2].set_image(Gtk.Image.new_from_icon_name("media-playback-stop-symbolic", Gtk.IconSize.DND))
        subprocess.run(["pkill", "-x", "swayidle"])      # the screen stays on while recording (aeon-bosta starts it again)
        s.tick(run); GLib.timeout_add(500, s.tick, run)
    def tick(s, run):
        r = s.rec
        if run != s.run or not r: return False
        now = time.monotonic()
        if r["end"]:
            if now - r["end"] > 8: s.finished(False)
            return True
        q = int(now - r["start"]); s.say("● %d:%02d%s" % (q // 60, q % 60, "" if r["sound"] else "  (sessiz)"), 0)
        try: free = shutil.disk_usage(os.path.dirname(r["file"])).free
        except OSError: free = 0
        if free < RESERVE: s.finish()
        return True
    def message(s, bus, m, run):
        if run != s.run or not s.rec: return
        if m.type == Gst.MessageType.EOS: s.finished(True)
        elif m.type == Gst.MessageType.ERROR:
            print("video:", m.parse_error(), flush=True); r = s.rec; early = time.monotonic() - r["start"] < 3
            if r["sound"] and early and not r["end"]:      # no microphone: better without sound than not at all
                s.ended(); s.c.stop(); s.record(r["file"], r["where"], False)
            else: s.finished(False)
    def finish(s):
        if s.rec and not s.rec["end"]: s.rec["end"] = time.monotonic(); s.say("Kaydediliyor…", 0); s.c.pipe.send_event(Gst.Event.new_eos())
    def ended(s):
        r, s.rec = s.rec, None; s.run += 1; s.c.pipe.get_bus().remove_signal_watch(); subprocess.Popen(["/usr/local/bin/aeon-bosta"])
        s.buttons[2].set_image(Gtk.Image.new_from_icon_name("media-record-symbolic", Gtk.IconSize.DND))
        for b in (1, 3, 4): s.buttons[b].set_sensitive(True)
        return r
    def finished(s, ok):
        r = s.ended(); s.c.stop(); kept = s.safe(r["file"])
        if kept: s.last = r["file"]
        if s.closing: s.destroy(); return
        s.live(); s.say("Video kaydedildi: " + r["where"] if ok and kept else "Video yarım kaldı: " + r["where"] if kept else "Video kaydedilemedi")
    def close_it(s, *_):      # closing during a recording: end the file properly first
        if not s.rec: return False
        s.closing = True; s.finish(); return True
    def open(s, *_):
        d = os.path.dirname(s.last) if s.last and os.path.exists(s.last) else s.folder()[0]
        Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(s.last if s.last and os.path.exists(s.last) else d).get_uri(), None)

class App(Gtk.Application):
    def __init__(s): super().__init__(application_id="org.aeon.Kamera")
    def do_activate(s): (s.get_active_window() or Window(s)).present()
if __name__ == "__main__": App().run()
