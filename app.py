import json
import os
import threading
import unicodedata

import webview
from PyObjCTools import AppHelper

BASE = os.path.dirname(os.path.abspath(__file__))
SCORES = os.path.join(BASE, "scores")
# 화면마다 설정 형식이 달라서 파일을 나눈다.
STATE_FILES = {"backing": "meta.json", "score": "score_meta.json"}
APP_STATE_FILE = os.path.join(SCORES, ".app_state.json")
PRESETS_FILE = os.path.join(SCORES, ".metronome_presets.json")
TABS = ["backing-track-sync-editor.html", "score-player.html", "simple.html"]
app_state_lock = threading.Lock()
NS_FULLSCREEN_MASK = 1 << 14  # NSWindowStyleMaskFullScreen


def list_files():
    """scores/ 안의 파일을 "곡이름/파일명" 목록으로 돌려준다. 어떤 파일을 쓸지는 HTML이 고른다."""
    if not os.path.isdir(SCORES):
        return []
    return [
        f"{song}/{name}"
        for song in sorted(os.listdir(SCORES))
        if os.path.isdir(os.path.join(SCORES, song))
        for name in sorted(os.listdir(os.path.join(SCORES, song)))
    ]


def state_path(song, kind="backing"):
    if song not in os.listdir(SCORES):
        raise ValueError(f"scores/ 안에 없는 곡입니다: {song}")
    return os.path.join(SCORES, song, STATE_FILES[kind])


def load_state(song, kind="backing"):
    return read_json(state_path(song, kind))


def read_json(path):
    if not os.path.exists(path):
        return None
    # 파일이 깨졌으면 여기서 에러가 난다. "저장값 없음"으로 넘기면 다음 저장 때 덮어써버린다.
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_state(song, state_json, kind="backing"):
    write_json(state_path(song, kind), json.loads(state_json))


def write_json(path, data):
    # 쓰는 도중 앱이 꺼져도 기존 파일이 깨지지 않게, 다 쓴 다음 바꿔치기한다.
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_presets():
    return read_json(PRESETS_FILE) or {}


def save_presets(presets_json):
    write_json(PRESETS_FILE, json.loads(presets_json))


def load_app_state():
    """닫을 때의 상태(보던 탭, 탭마다 열었던 곡, 메트로놈 값). 깨졌으면 처음 상태로 시작한다."""
    try:
        return read_json(APP_STATE_FILE) or {}
    except ValueError:
        return {}


def save_app_state(changes_json):
    # 호출마다 스레드가 따로라, 읽고 합쳐서 쓰는 동안 다른 저장이 끼어들지 않게 한다.
    with app_state_lock:
        write_json(APP_STATE_FILE, load_app_state() | json.loads(changes_json))


def import_states(path):
    """브라우저에서 내보낸 {곡이름: 설정} 파일을 곡 폴더마다 meta.json으로 나눠 저장한다."""
    with open(path, encoding="utf-8") as f:
        states = json.load(f)
    if not isinstance(states, dict) or not all(
        isinstance(s, dict) and isinstance(s.get("lines"), list) for s in states.values()
    ):
        raise ValueError("설정 내보내기로 만든 파일이 아닙니다.")
    # 한글 이름은 자모 분리 여부가 다를 수 있어서 맞춰서 비교한다.
    folders = {unicodedata.normalize("NFC", d): d for d in os.listdir(SCORES)}
    result = {"imported": [], "existing": [], "missing": []}
    for name, state in states.items():
        song = folders.get(unicodedata.normalize("NFC", name))
        if song is None or not os.path.isdir(os.path.join(SCORES, song)):
            result["missing"].append(name)
        elif os.path.exists(state_path(song)):
            result["existing"].append(name)
        else:
            save_state(song, json.dumps(state))
            result["imported"].append(name)
    return result


def import_browser_settings():
    picked = webview.windows[0].create_file_dialog(
        webview.FileDialog.OPEN, file_types=("JSON (*.json)",)
    )
    return import_states(picked[0]) if picked else None


def set_fullscreen(on):
    # pywebview의 toggle_fullscreen은 초록 버튼으로 나간 걸 몰라서 상태가 어긋난다.
    # 그래서 창의 실제 상태를 보고 맥 API를 직접 부른다.
    native = webview.windows[0].native

    def apply():
        if bool(native.styleMask() & NS_FULLSCREEN_MASK) != on:
            native.toggleFullScreen_(None)

    AppHelper.callAfter(apply)


def main():
    tab = load_app_state().get("tab")
    window = webview.create_window(
        "기타 탭 연습", tab if tab in TABS else TABS[0], width=1000, height=900
    )
    window.expose(
        list_files,
        load_state,
        save_state,
        load_app_state,
        save_app_state,
        load_presets,
        save_presets,
        import_browser_settings,
        set_fullscreen,
    )
    # 초록 버튼 등으로 전체화면을 나가면 연습 모드도 같이 끝낸다.
    window.events.restored += lambda: window.evaluate_js(
        "if (typeof practiceMode !== 'undefined' && practiceMode) exitPracticeFullscreen()"
    )
    webview.start()
    # 저장 직후에 창을 닫으면 pywebview가 닫힌 창에 결과를 돌려주려다 영원히 기다려서
    # 프로세스가 안 끝난다. 진행 중인 저장만 잠깐 기다려주고 직접 끝낸다.
    for thread in threading.enumerate():
        if thread is not threading.current_thread() and not thread.daemon:
            thread.join(1)
    os._exit(0)


if __name__ == "__main__":
    main()
