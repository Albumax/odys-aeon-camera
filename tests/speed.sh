D=$(for m in /dev/media*; do media-ctl -d $m -p | grep -q '^driver.*rockchip-cif' && echo $m; done); V=$(media-ctl -d $D -e rkcif-dvp0-id0)
for e in "gc2035 3-003c" rkcif-dvp0; do media-ctl -d $D -V "\"$e\":0[fmt:UYVY8_2X8/800x600 field:none]"; done
S="v4l2src device=$V num-buffers=60 ! video/x-raw,format=NV12,width=800,height=600"
t(){ s=$(date +%s%N); timeout 20 gst-launch-1.0 -q $S ! $2 2>&1 | tail -1; e=$(date +%s%N); echo "kamera $c $1: 60 kare $(( (e-s)/1000000 )) ms"; }
for c in 0 1; do echo $c > /sys/module/gc2035/parameters/camera; t bos fakesink; t vp8 "queue ! videoconvert ! vp8enc deadline=1 cpu-used=16 threads=2 target-bitrate=2500000 ! fakesink"; done
