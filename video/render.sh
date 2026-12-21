#!/bin/sh
cd "$(dirname "$0")/.." || exit 1
B=${BLENDER:-$HOME/blender42/blender-4.2.23-linux-x64/blender}
"$B" -b -noaudio -P video.py -- anim > video/anim.log 2>&1 && "$B" -b -noaudio -P videoyap.py > video/mp4.log 2>&1
echo "kare: $(ls video/kare | wc -l)"; grep -E 'Error|Traceback' video/anim.log video/mp4.log | head; ls -la shadowbox_tanitim.mp4
