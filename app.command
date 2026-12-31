#!/bin/bash
cd "$(dirname "$0")"
source .venv/bin/activate
python3 app.py || exit 1  # 오류로 끝나면 메시지를 볼 수 있게 창을 남긴다

# 정상 종료면 이 터미널 창을 닫는다. 셸이 끝난 뒤에 닫아야 확인 창이 안 뜨고,
# 다른 작업이 돌고 있는 창(터미널에서 직접 실행한 경우)은 닫지 않는다.
nohup osascript - "$(tty)" >/dev/null 2>&1 <<'EOS' &
on run argv
  delay 1
  tell application "Terminal"
    repeat with w in (every window whose visible is true)
      if (count of tabs of w) is 1 and tty of tab 1 of w is (item 1 of argv) and (count of processes of tab 1 of w) is 0 then
        close w
        exit repeat
      end if
    end repeat
  end tell
end run
EOS
