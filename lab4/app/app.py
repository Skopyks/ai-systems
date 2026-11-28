import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk

from openai import (
    OpenAI, APIConnectionError, APITimeoutError, APIStatusError
)

ROOT = Path(__file__).resolve().parent
MODEL = "german-tutor-q8"
SYSTEM_PROMPT = (ROOT / "system_prompt.txt").read_text(
    encoding="utf-8-sig"
).strip()

client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="local",
    timeout=120,
    max_retries=0
)

events = queue.Queue()
busy = False

window = tk.Tk()
window.title("Deutsch A1-A2 | Богдан Хробуст")
window.geometry("900x760")
window.minsize(700, 600)
window.configure(bg="#f4f6fa")

style = ttk.Style()
style.theme_use("clam")
style.configure("TButton", font=("Segoe UI", 11), padding=8)

frame = ttk.Frame(window, padding=20)
frame.pack(fill="both", expand=True)

ttk.Label(
    frame, text="Deutsch A1-A2",
    font=("Segoe UI", 24, "bold")
).pack(anchor="w")

ttk.Label(
    frame,
    text="Виправлення речень, пояснення та вправи з німецької",
    font=("Segoe UI", 11)
).pack(anchor="w", pady=(4, 14))

ttk.Label(
    frame, text="Твоє запитання або речення:",
    font=("Segoe UI", 11, "bold")
).pack(anchor="w")

question = scrolledtext.ScrolledText(
    frame, height=6, wrap="word", font=("Segoe UI", 12)
)
question.pack(fill="x", pady=(6, 8))

examples = [
    "Виправ речення: Meine Schwester gebt mir ein Buch.",
    "Дай лише правильний варіант: Mein Bruder fahrt nach Berlin.",
    "Створи 3 вправи на haben з пропусками. Не показуй відповіді."
]

example_choice = ttk.Combobox(
    frame, values=examples, state="readonly", font=("Segoe UI", 10)
)
example_choice.set("Обрати приклад")
example_choice.pack(fill="x", pady=(0, 10))

buttons = ttk.Frame(frame)
buttons.pack(fill="x")

status = tk.StringVar(value="Готово до роботи")
ttk.Label(frame, textvariable=status).pack(anchor="w", pady=10)

ttk.Label(
    frame, text="Відповідь:", font=("Segoe UI", 11, "bold")
).pack(anchor="w")

answer = scrolledtext.ScrolledText(
    frame, wrap="word", font=("Segoe UI", 12), state="disabled"
)
answer.pack(fill="both", expand=True, pady=(6, 10))

ttk.Label(
    frame,
    text="Навчальний прототип. Модель може помилятися у правилах і відповідях.",
    wraplength=800
).pack(anchor="w")


def show_text(text, clear=False):
    answer.configure(state="normal")
    if clear:
        answer.delete("1.0", "end")
    answer.insert("end", text)
    answer.see("end")
    answer.configure(state="disabled")


def worker(prompt):
    received = False
    try:
        with client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ],
            temperature=0,
            seed=21,
            max_tokens=400,
            stream=True
        ) as stream:
            for chunk in stream:
                if not chunk.choices:
                    continue

                choice = chunk.choices[0]
                text = choice.delta.content
                if text:
                    received = True
                    events.put(("text", text))

                if choice.finish_reason == "length":
                    events.put(("text",
                        "\n\n[Досягнуто ліміту відповіді 400 токенів.]"
                    ))

        if not received:
            raise ValueError("Модель повернула порожню відповідь.")

        events.put(("done", "Відповідь отримано"))

    except APITimeoutError:
        events.put(("error",
            "Час очікування вичерпано. Перевір Ollama та спробуй ще раз."
        ))
    except APIConnectionError:
        events.put(("error",
            "Немає з’єднання з Ollama. Запусти Ollama та повтори запит."
        ))
    except APIStatusError as error:
        events.put(("error",
            f"Помилка сервера HTTP {error.status_code}. "
            "Перевір, чи створено модель german-tutor-q8."
        ))
    except Exception as error:
        events.put(("error", f"Не вдалося отримати відповідь: {error}"))


def send():
    global busy

    if busy:
        return

    prompt = question.get("1.0", "end").strip()
    if not prompt:
        status.set("Спочатку введи запитання або речення.")
        return

    if len(prompt) > 2500:
        status.set("Запит надто довгий. Залиш до 2500 символів.")
        return

    busy = True
    send_button.configure(state="disabled")
    example_choice.configure(state="disabled")
    question.configure(state="disabled")
    show_text("", clear=True)
    status.set("Модель готує відповідь…")
    progress.start(12)

    threading.Thread(
        target=worker, args=(prompt,), daemon=True
    ).start()


def poll():
    global busy

    try:
        while True:
            kind, text = events.get_nowait()

            if kind == "text":
                show_text(text)
            else:
                if kind == "error":
                    show_text("\n\n" + text)

                status.set(text)
                busy = False
                progress.stop()
                send_button.configure(state="normal")
                example_choice.configure(state="readonly")
                question.configure(state="normal")
    except queue.Empty:
        pass

    window.after(50, poll)


def choose_example(event):
    if not busy:
        question.delete("1.0", "end")
        question.insert("1.0", example_choice.get())


send_button = ttk.Button(buttons, text="Надіслати", command=send)
send_button.pack(side="left")

progress = ttk.Progressbar(buttons, mode="indeterminate", length=200)
progress.pack(side="left", padx=15)

example_choice.bind("<<ComboboxSelected>>", choose_example)


def clipboard_shortcuts(event):
    if busy:
        return "break"

    actions = {
        67: "<<Copy>>",
        86: "<<Paste>>",
        88: "<<Cut>>",
    }

    if event.keycode == 65:
        question.tag_add("sel", "1.0", "end-1c")
        return "break"

    action = actions.get(event.keycode)
    if action:
        question.event_generate(action)
        return "break"


question.bind("<Control-KeyPress>", clipboard_shortcuts)

window.after(50, poll)
window.mainloop()
