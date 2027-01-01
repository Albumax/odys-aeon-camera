# GC2035 camera driver and touch camera app

A Linux driver for the GalaxyCore **GC2035** sensor and a simple camera app for touchscreens. The Odys Aeon has two of these sensors **at the same I2C address**; the driver uses their power-down pins to talk to one at a time.

## Results on the tablet

- Photos at 1600x1200
- Video with sound at 800x600, up to about 10 frames per second (the sensor's own limit)
- Front and rear camera, saving to the tablet or the SD card

## Files

| File | Purpose |
|---|---|
| `gc2035.c`, `gc2035_tablo.h` | Sensor driver and register tables |
| `kamera.py` | The app: live view, photo, video, camera switch (GTK 3, GStreamer, Turkish interface) |
| `*.rules` | udev rules for camera and SD card access |
| `sinama/` | Test scripts |

The driver needs the RK3066 camera interface patches from [odys-aeon-kernel](https://github.com/Albumax/odys-aeon-kernel).

**Why MJPEG?** On this processor VP8 and H.264 encoding managed only 5-6 frames per second.

---

Part of the [Odys Aeon project](https://github.com/Albumax/odys-aeon).

## License

GPL-2.0 (driver), MIT (app). Files with their own license header keep it. No warranty; use at your own risk.
