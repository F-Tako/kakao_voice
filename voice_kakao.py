"""
음성 → 카카오톡 클립보드 자동 복사 앱
작은 도크 윈도우 형태

필요 라이브러리 설치:
    pip install SpeechRecognition pyperclip PyAudio

PyAudio 설치 오류시 (Windows):
    pip install pipwin
    pipwin install pyaudio
"""

import tkinter as tk
from tkinter import font as tkfont
import threading
import queue
import time
import pyperclip

try:
    import speech_recognition as sr
except ImportError:
    import sys, subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "SpeechRecognition"])
    import speech_recognition as sr

# ── 색상 ──
BG        = "#1a1400"
BG2       = "#231c00"
BORDER    = "#3a3000"
KAKAO     = "#FEE500"
KAKAO_DRK = "#3C1E1E"
TEXT      = "#f0e8c8"
TEXT_DIM  = "#7a6a3a"
GREEN     = "#00e580"
RED       = "#ff6b35"

class VoiceKakaoApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("🎤 음성 → 카카오톡")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        # 항상 위에 표시
        self.root.attributes("-topmost", True)

        # 창 크기 및 위치 (오른쪽 하단)
        w, h = 300, 420
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = sw - w - 20
        y = sh - h - 60
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        # 테두리 없는 깔끔한 창
        self.root.overrideredirect(False)

        # 상태 변수
        self.is_listening = False
        self.recognizer = sr.Recognizer()
        self.recognizer.pause_threshold = 0.8
        self.recognizer.energy_threshold = 300
        self.mic = None
        self.stop_event = threading.Event()
        self.result_queue = queue.Queue()
        self.messages = []
        self.last_text = ""

        self._build_ui()
        self._try_init_mic()
        self._poll_results()

        # 드래그 이동
        self.root.bind("<Button-1>", self._drag_start)
        self.root.bind("<B1-Motion>", self._drag_move)
        self._drag_x = 0
        self._drag_y = 0

        self.root.mainloop()

    # ── UI 구성 ──
    def _build_ui(self):
        # 타이틀바
        title_bar = tk.Frame(self.root, bg=KAKAO, height=36)
        title_bar.pack(fill="x")
        title_bar.pack_propagate(False)

        tk.Label(title_bar, text="💬  음성 → 카카오톡",
                 bg=KAKAO, fg=KAKAO_DRK,
                 font=("맑은 고딕", 10, "bold")).pack(side="left", padx=10)

        # 닫기 버튼
        btn_close = tk.Button(title_bar, text="✕", bg=KAKAO, fg=KAKAO_DRK,
                              relief="flat", font=("맑은 고딕", 10, "bold"),
                              cursor="hand2", command=self.root.destroy,
                              padx=8)
        btn_close.pack(side="right")

        # 상태 표시
        self.status_frame = tk.Frame(self.root, bg=BG2, height=28)
        self.status_frame.pack(fill="x")
        self.status_frame.pack_propagate(False)

        self.status_dot = tk.Label(self.status_frame, text="●", fg=TEXT_DIM, bg=BG2,
                                   font=("맑은 고딕", 8))
        self.status_dot.pack(side="left", padx=(10, 4))

        self.status_label = tk.Label(self.status_frame, text="마이크 초기화 중...",
                                     fg=TEXT_DIM, bg=BG2, font=("맑은 고딕", 8))
        self.status_label.pack(side="left")

        # 복사 알림 배너 (평소에는 숨김)
        self.banner = tk.Label(self.root, text="", bg=KAKAO, fg=KAKAO_DRK,
                               font=("맑은 고딕", 9, "bold"), pady=4)

        # 메시지 리스트
        list_frame = tk.Frame(self.root, bg=BG, padx=6, pady=6)
        list_frame.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(list_frame, bg=BG, highlightthickness=0)
        scrollbar = tk.Scrollbar(list_frame, orient="vertical",
                                 command=self.canvas.yview,
                                 bg=BG, troughcolor=BG2)
        self.canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.msg_frame = tk.Frame(self.canvas, bg=BG)
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.msg_frame, anchor="nw"
        )
        self.msg_frame.bind("<Configure>", self._on_frame_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        # 실시간 미리보기
        preview_frame = tk.Frame(self.root, bg=BG2, padx=8, pady=6)
        preview_frame.pack(fill="x")

        self.preview_label = tk.Label(preview_frame,
                                      text="음성을 인식하면 여기에 표시됩니다...",
                                      fg=TEXT_DIM, bg=BG2, font=("맑은 고딕", 9),
                                      wraplength=270, justify="left", anchor="w")
        self.preview_label.pack(fill="x")

        # 하단 버튼
        btn_frame = tk.Frame(self.root, bg=BG, padx=8, pady=8)
        btn_frame.pack(fill="x")

        # 마이크 버튼
        self.btn_mic = tk.Button(btn_frame, text="🎤  시작",
                                 bg=KAKAO, fg=KAKAO_DRK,
                                 font=("맑은 고딕", 10, "bold"),
                                 relief="flat", cursor="hand2",
                                 pady=7, command=self._toggle_mic)
        self.btn_mic.pack(fill="x", pady=(0, 6))

        # 보조 버튼들
        sub_frame = tk.Frame(btn_frame, bg=BG)
        sub_frame.pack(fill="x")

        self.btn_copy_last = tk.Button(sub_frame, text="↩ 다시 복사",
                                       bg=BG2, fg=TEXT_DIM,
                                       font=("맑은 고딕", 8),
                                       relief="flat", cursor="hand2",
                                       command=self._copy_last)
        self.btn_copy_last.pack(side="left", fill="x", expand=True, padx=(0, 3))

        self.btn_clear = tk.Button(sub_frame, text="🗑 지우기",
                                   bg=BG2, fg=TEXT_DIM,
                                   font=("맑은 고딕", 8),
                                   relief="flat", cursor="hand2",
                                   command=self._clear)
        self.btn_clear.pack(side="left", fill="x", expand=True, padx=(3, 0))

    # ── 마이크 초기화 ──
    def _try_init_mic(self):
        def init():
            try:
                self.mic = sr.Microphone()
                with self.mic as src:
                    self.recognizer.adjust_for_ambient_noise(src, duration=0.5)
                self.root.after(0, lambda: self._set_status("준비됨", GREEN))
                self.root.after(0, lambda: self.btn_mic.config(state="normal"))
            except Exception as e:
                self.root.after(0, lambda: self._set_status(f"마이크 오류: {e}", RED))
                self.root.after(0, lambda: self.btn_mic.config(state="disabled"))

        threading.Thread(target=init, daemon=True).start()

    # ── 상태 표시 ──
    def _set_status(self, text, color=TEXT_DIM):
        self.status_dot.config(fg=color)
        self.status_label.config(text=text, fg=color)

    # ── 마이크 토글 ──
    def _toggle_mic(self):
        if self.is_listening:
            self._stop_listening()
        else:
            self._start_listening()

    def _start_listening(self):
        self.is_listening = True
        self.stop_event.clear()
        self.btn_mic.config(text="⏹  중지", bg=RED, fg="white")
        self._set_status("인식 중...", RED)
        threading.Thread(target=self._listen_loop, daemon=True).start()

    def _stop_listening(self):
        self.is_listening = False
        self.stop_event.set()
        self.btn_mic.config(text="🎤  시작", bg=KAKAO, fg=KAKAO_DRK)
        self._set_status("준비됨", GREEN)
        self.preview_label.config(text="음성을 인식하면 여기에 표시됩니다...", fg=TEXT_DIM)

    # ── 음성 인식 루프 ──
    def _listen_loop(self):
        with self.mic as src:
            while not self.stop_event.is_set():
                try:
                    audio = self.recognizer.listen(src, timeout=1, phrase_time_limit=10)
                    # 인식 중 UI 업데이트
                    self.root.after(0, lambda: self.preview_label.config(
                        text="인식 처리 중...", fg=KAKAO))
                    # Google STT
                    text = self.recognizer.recognize_google(audio, language="ko-KR")
                    if text.strip():
                        self.result_queue.put(("final", text.strip()))
                except sr.WaitTimeoutError:
                    pass
                except sr.UnknownValueError:
                    self.root.after(0, lambda: self.preview_label.config(
                        text="듣고 있습니다...", fg=TEXT_DIM))
                except sr.RequestError as e:
                    self.result_queue.put(("error", f"인터넷 오류: {e}"))
                    break
                except Exception:
                    pass

    # ── 결과 폴링 (메인 스레드) ──
    def _poll_results(self):
        try:
            while True:
                kind, text = self.result_queue.get_nowait()
                if kind == "final":
                    self._add_message(text)
                elif kind == "error":
                    self._set_status(text, RED)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_results)

    # ── 메시지 추가 + 자동 복사 ──
    def _add_message(self, text):
        self.last_text = text
        self.messages.append(text)
        t = time.strftime("%H:%M")

        # 말풍선 프레임
        row = tk.Frame(self.msg_frame, bg=BG, pady=3)
        row.pack(fill="x", padx=4)

        time_lbl = tk.Label(row, text=t, fg=TEXT_DIM, bg=BG, font=("맑은 고딕", 7))
        time_lbl.pack(anchor="e")

        bubble_btn = tk.Button(row, text=text,
                               bg=KAKAO, fg=KAKAO_DRK,
                               font=("맑은 고딕", 9),
                               relief="flat", cursor="hand2",
                               wraplength=230, justify="left",
                               padx=10, pady=6, anchor="w",
                               command=lambda t=text: self._manual_copy(t))
        bubble_btn.pack(anchor="e")

        # 스크롤 맨 아래
        self.root.after(50, lambda: self.canvas.yview_moveto(1.0))

        # 미리보기 업데이트
        self.preview_label.config(text=f'✓ "{text[:30]}{"..." if len(text)>30 else ""}"', fg=GREEN)

        # 자동 클립보드 복사
        try:
            pyperclip.copy(text)
            self._show_banner(f"📋 복사됨 — 카카오톡에서 Ctrl+V")
        except Exception:
            self._show_banner("⚠️ 복사 실패 — 말풍선을 클릭하세요")

    # ── 수동 복사 (말풍선 클릭) ──
    def _manual_copy(self, text):
        try:
            pyperclip.copy(text)
            self._show_banner(f"📋 복사됨 — 카카오톡에서 Ctrl+V")
        except Exception:
            pass

    # ── 마지막 메시지 다시 복사 ──
    def _copy_last(self):
        if self.last_text:
            try:
                pyperclip.copy(self.last_text)
                self._show_banner("↩ 마지막 메시지 다시 복사됨!")
            except Exception:
                pass
        else:
            self._show_banner("⚠️ 복사할 메시지가 없습니다")

    # ── 배너 표시 ──
    def _show_banner(self, msg):
        self.banner.config(text=msg)
        self.banner.pack(fill="x", after=self.status_frame)
        self.root.after(2500, self._hide_banner)

    def _hide_banner(self):
        self.banner.pack_forget()

    # ── 메시지 지우기 ──
    def _clear(self):
        for w in self.msg_frame.winfo_children():
            w.destroy()
        self.messages.clear()
        self.last_text = ""
        self.preview_label.config(text="음성을 인식하면 여기에 표시됩니다...", fg=TEXT_DIM)

    # ── 스크롤 ──
    def _on_frame_configure(self, e):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, e):
        self.canvas.itemconfig(self.canvas_window, width=e.width)

    # ── 창 드래그 ──
    def _drag_start(self, e):
        self._drag_x = e.x
        self._drag_y = e.y

    def _drag_move(self, e):
        x = self.root.winfo_x() + (e.x - self._drag_x)
        y = self.root.winfo_y() + (e.y - self._drag_y)
        self.root.geometry(f"+{x}+{y}")


if __name__ == "__main__":
    VoiceKakaoApp()
