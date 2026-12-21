#!/bin/sh
# Cift tiklayinca da calisir: hata olursa pencereyle bildirir.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
[ -t 1 ] && exec python3 app.py "$@"
log="${XDG_CACHE_HOME:-$HOME/.cache}/shadowbox.log"
python3 app.py "$@" >"$log" 2>&1 || {
    kdialog --title "Shadowbox Studio" --error "Program açılamadı:
$(tail -n 8 "$log")" 2>/dev/null || notify-send "Shadowbox Studio açılamadı" "Ayrıntı: $log"
}
