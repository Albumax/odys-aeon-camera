n=$(dmesg | wc -l); lsmod | grep -q rockchip_cif || { sync; insmod /root/kam/rockchip-cif.ko; sleep 2; }
for m in /dev/media*; do media-ctl -d $m -p 2>/dev/null | grep -q '^driver.*rockchip-cif' && D=$m; done; echo medya $D; media-ctl -d $D -p | grep -E 'entity|->|<-|fmt' | head -14
V=$(media-ctl -d $D -e rkcif-dvp0-id0); echo $V
for c in 0 1; do echo $c > /sys/module/gc2035/parameters/camera
 media-ctl -d $D -l '"gc2035 3-003c":0->"rkcif-dvp0":0[1]'; media-ctl -d $D -V '"gc2035 3-003c":0[fmt:UYVY8_2X8/800x600 field:none]'; media-ctl -d $D -V '"rkcif-dvp0":0[fmt:UYVY8_2X8/800x600 field:none]'
 timeout 12 v4l2-ctl -d $V --set-fmt-video=width=800,height=600,pixelformat=NV12 --stream-mmap=4 --stream-skip=25 --stream-count=1 --stream-to=/tmp/k$c.nv12 2>&1 | tail -2; ls -l /tmp/k$c.nv12 | awk '{print $5}'; done
dmesg | tail -n +$((n+1)) | tail -8 | cut -c1-140; grep 10108000 /proc/interrupts
