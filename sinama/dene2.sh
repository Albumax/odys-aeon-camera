W=$(ls /run/user/1000 | grep -E '^wayland-[0-9]+$' | head -1); pgrep -f telemetri.py >/dev/null && echo "not: diger program da calisiyor"
python3 - <<'P'
t=open('/tmp/dene.py').read(); i=t.index('steps ='); j=t.index('\n',i)
open('/tmp/dene3.py','w').write(t[:i]+"steps = [(5, lambda: b(2)), (14, lambda: b(2)), (4, lambda: w().close())]"+t[j:])
P
runuser -u odys -- env XDG_RUNTIME_DIR=/run/user/1000 systemd-run --user --quiet --collect --unit=kamdene2 -E WAYLAND_DISPLAY=$W -p StandardOutput=file:/tmp/kamdene2.txt -p StandardError=file:/tmp/kamdene2.txt python3 /tmp/dene3.py
sleep 15; runuser -u odys -- env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=$W grim -s 0.5 /tmp/uyg.png; sleep 13; cut -c1-200 /tmp/kamdene2.txt
f=$(ls -t /home/odys/Resimler/Kamera/*.mkv | head -1); ls -l $f | awk '{print $5,$9}'
timeout 15 gst-launch-1.0 -v filesrc location=$f ! matroskademux ! identity silent=false ! fakesink 2>&1 | grep -oE 'pts: [0-9:.]+' | sed 's/.*://' | awk '{if(NR>1){d=$1-p; if(d>m)m=d}; p=$1} END{print NR" kare", p" sn", "en uzun ara "m}'
timeout 15 gst-launch-1.0 -m filesrc location=$f ! matroskademux name=d d. ! opusparse ! opusdec ! audioconvert ! level interval=2000000000 ! fakesink 2>&1 | grep -oE 'rms=[^}>]*[}>]' | head -4
