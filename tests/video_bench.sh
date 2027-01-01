for e in opusenc vorbisenc matroskamux webmmux mp4mux avimux v4l2h264enc v4l2vp8enc openh264enc avenc_mpeg4 avenc_h264_v4l2m2m level audioresample tee; do gst-inspect-1.0 --exists $e && echo -n "$e "; done; echo
arecord -l 2>/dev/null | grep ^card
cat > /tmp/o.sh <<'U'
export XDG_RUNTIME_DIR=/run/user/$(id -u)
pactl info 2>/dev/null | grep -E 'Default S|Varsay'; pactl list short sources
echo "ses seviyesi:"; timeout 6 gst-launch-1.0 -m pulsesrc num-buffers=300 ! audio/x-raw,rate=48000,channels=1 ! level interval=500000000 ! fakesink 2>&1 | grep -oE 'rms=[^;]*|peak=[^;]*|ERROR.*|HATA.*' | tail -6
U
su odys -c "bash /tmp/o.sh"
t(){ s=$(date +%s.%N); timeout 25 gst-launch-1.0 -q videotestsrc num-buffers=100 pattern=smpte ! video/x-raw,format=NV12,width=800,height=600,framerate=10/1 ! "$@" 2>&1 | tail -2; e=$(date +%s.%N); echo "$1 100 kare $(python3 -c "print(round($e-$s,1))") sn"; }
t videoconvert ! vp8enc deadline=1 cpu-used=16 threads=2 target-bitrate=2000000 ! fakesink
t jpegenc quality=85 ! fakesink
