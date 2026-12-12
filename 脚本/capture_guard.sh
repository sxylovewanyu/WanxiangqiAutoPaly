#!/bin/bash
# capture/vision_ocr 内存守卫（12-10：capture 5分钟漏1GB）：RSS 超 600MB 就杀，bot 会自动重拉
LIM=614400
for pat in '.cache/capture' 'vision_ocr'; do
  for pid in $(pgrep -f "$pat" 2>/dev/null); do
    rss=$(ps -o rss= -p $pid 2>/dev/null | tr -d ' ')
    [ -z "$rss" ] && continue
    if [ "$rss" -gt "$LIM" ]; then
      kill $pid 2>/dev/null
      echo "$(date '+%F %T') killed $pat pid=$pid rss=$((rss/1024))MB" >> /Users/sun/workspace/AotolayWanxiangqi/日志/capture_guard.log
    fi
  done
done