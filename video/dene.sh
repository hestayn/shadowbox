#!/bin/sh
cd "$(dirname "$0")/.." || exit 1
"$HOME/blender42/blender-4.2.23-linux-x64/blender" -b -noaudio -P video.py -- stills "$1" > video/deneme.log 2>&1
grep -E 'Error|Traceback|line [0-9]' video/deneme.log | head
