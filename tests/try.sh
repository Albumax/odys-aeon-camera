W=$(ls /run/user/1000 | grep -E '^wayland-[0-9]+$' | head -1)
su odys -c "export XDG_RUNTIME_DIR=/run/user/1000; systemd-run --user --quiet --collect --unit=kamdene -E WAYLAND_DISPLAY=$W -p StandardOutput=file:/tmp/kamdene.txt -p StandardError=file:/tmp/kamdene.txt python3 /tmp/dene.py"
sleep 42; top -bn1 | sed -n 7,11p; sleep 20; cat /tmp/kamdene.txt | cut -c1-260
