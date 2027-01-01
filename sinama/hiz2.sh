D=$(for m in /dev/media*; do media-ctl -d $m -p | grep -q '^driver.*rockchip-cif' && echo $m; done); V=$(media-ctl -d $D -e rkcif-dvp0-id0)
for e in "gc2035 3-003c" rkcif-dvp0; do media-ctl -d $D -V "\"$e\":0[fmt:UYVY8_2X8/800x600 field:none]"; done; echo 0 > /sys/module/gc2035/parameters/camera
timeout 12 v4l2-ctl -d $V --set-fmt-video=width=800,height=600,pixelformat=NV12 --stream-mmap=4 --stream-skip=8 --stream-count=40 --stream-to=/tmp/h.nv12 2>&1 | grep -oE '[0-9.]+ fps' | tail -1
pgrep -f telemetri.py >/dev/null && echo "diger program acik"; cat /proc/loadavg
t(){ s=$(date +%s%N); timeout 14 gst-launch-1.0 -q filesrc location=/tmp/h.nv12 blocksize=720000 ! rawvideoparse format=nv12 width=800 height=600 framerate=10/1 ! videoconvert ! video/x-raw,format=I420 ! $2 ! filesink location=/tmp/c.bin 2>&1 | tail -1; e=$(date +%s%N); echo "$1: kare basina $(( (e-s)/40000000 )) ms, $(stat -c %s /tmp/c.bin) bayt"; }
t bos identity
t vp8 "vp8enc deadline=1 cpu-used=16 threads=2 target-bitrate=2500000"
t vp8-hizli "vp8enc deadline=1 cpu-used=16 threads=2 target-bitrate=2500000 token-partitions=1 static-threshold=500 noise-sensitivity=0 error-resilient=partitions"
t h264 "openh264enc complexity=low bitrate=2500000 rate-control=bitrate multi-thread=2 enable-denoise=false background-detection=false"
t mpeg4 "avenc_mpeg4 bitrate=3000000"
t mjpeg "jpegenc quality=80 idct-method=ifast"
rm -f /tmp/h.nv12 /tmp/c.bin
