"""Interactive practice with synthetic HTTP metrics; no I/O or saved answers."""
import tkinter as tk
from tkinter import ttk

from cyberwatch.http_challenge import CASES, FOCUS, chart_evidence, rule_result
from cyberwatch.http_panel import STATUS, draw_charts, number
from cyberwatch.http_replay import Replay
from cyberwatch.theme import SURFACE


def build_http_challenge_tab(notebook):
    frame = ttk.Frame(notebook, padding=12)
    notebook.add(frame, text="Modo desafio")
    heading = ttk.Frame(frame)
    heading.pack(fill="x")
    ttk.Label(heading, text="Modo desafio", style="LabTitle.TLabel").pack(side="left")
    ttk.Label(heading, text="DADOS FICTÍCIOS · SEM REQUISIÇÕES", style="Meta.TLabel").pack(side="right")

    controls = ttk.Frame(frame)
    controls.pack(fill="x", pady=(8, 4))
    choice = ttk.Combobox(controls, state="readonly", width=14, values=[case.name for case in CASES])
    choice.pack(side="left")
    choice.current(0)
    ttk.Label(controls, text="Houve impacto no serviço no minuto destacado?").pack(side="left", padx=9)
    guess = tk.StringVar(master=frame)
    radios = []
    for label, value in (("Sim", "yes"), ("Não", "no")):
        radio = ttk.Radiobutton(controls, text=label, variable=guess, value=value)
        radio.pack(side="left", padx=3)
        radios.append(radio)

    playback = ttk.Frame(frame)
    playback.pack(fill="x", pady=(2, 5))
    progress = tk.StringVar(master=frame)
    ttk.Label(playback, textvariable=progress, style="Meta.TLabel").pack(side="left", padx=(0, 12))
    evidence = tk.StringVar(master=frame)
    result = tk.StringVar(master=frame)
    objective = tk.StringVar(master=frame)
    ttk.Label(frame, textvariable=evidence).pack(anchor="w", pady=(1, 5))
    ttk.Label(frame, textvariable=objective, style="Meta.TLabel").pack(anchor="w", pady=(0, 5))
    canvas = tk.Canvas(frame, bg=SURFACE, highlightthickness=0, height=250)
    canvas.pack(fill="both", expand=True)
    feedback = ttk.Label(frame, textvariable=result, justify="left", wraplength=650)
    feedback.pack(fill="x", pady=(8, 0))
    revealed = False
    case = CASES[0]
    rows = case.evidence()

    def redraw(_event=None):
        visible = chart_evidence(rows[:replay.shown], revealed=revealed)
        draw_charts(canvas, visible, min(FOCUS, replay.shown - 1))
        feedback.configure(wraplength=max(canvas.winfo_width() - 15, 300))

    def toggle_submit(*_args):
        enabled = replay.shown > FOCUS and bool(guess.get()) and not revealed
        submit.state(["!disabled"] if enabled else ["disabled"])

    def update_view():
        phase = replay.phase
        minute = rows[replay.shown - 1]["start_utc"][11:16]
        progress.set({
            "overview": "Todas as janelas",
            "playing": f"Reproduzindo · {replay.shown}/{replay.length} · {minute} UTC",
            "paused": f"Pausado · {replay.shown}/{replay.length} · {minute} UTC",
            "finished": f"Concluído · {replay.shown}/{replay.length} · {minute} UTC",
        }[phase])
        play_btn.state(["disabled"] if phase == "playing" else ["!disabled"])
        pause_btn.state(["!disabled"] if phase == "playing" else ["disabled"])
        for radio in radios:
            radio.state(["!disabled"] if replay.shown > FOCUS and not revealed else ["disabled"])
        toggle_submit()
        row = rows[min(FOCUS, replay.shown - 1)]
        label = "Minuto-alvo" if replay.shown > FOCUS else "Último minuto exibido"
        evidence.set(
            f'{label}: {row["method"]} {row["route"]}  |  {row["start_utc"][11:16]} UTC  |  '
            f'{row["requests"]} req/min  ·  p95 {row["p95_ms"]} ms  ·  {number(row["error_percent"])}% de erros 5xx'
        )
        if not revealed:
            result.set(
                "Observe o volume, a latência e os erros. Escolha uma resposta para revelar o contexto."
                if replay.shown > FOCUS else
                f'Avance até o minuto-alvo ({rows[FOCUS]["start_utc"][11:16]} UTC) para poder responder.'
            )
        redraw()

    def reset(_event=None):
        nonlocal revealed, case, rows
        revealed = False
        case = CASES[choice.current()]
        rows = case.evidence()
        replay.reset(len(rows))
        guess.set("")
        objective.set(f"Objetivo fictício: p95 até {case.latency_goal_ms} ms e erros 5xx até 2%.")
        update_view()

    def run(action):
        nonlocal revealed
        if replay.phase in {"overview", "finished"}:
            revealed = False
            guess.set("")
        action()

    def reveal():
        nonlocal revealed
        if replay.shown <= FOCUS or not guess.get() or revealed:
            return
        revealed = True
        status = rows[FOCUS]["status"]
        correct = (guess.get() == "yes") == case.impact
        result.set(
            f'{"Você acertou." if correct else "Sua hipótese não bateu com o cenário."} '
            f'Resposta esperada: {"houve" if case.impact else "não houve"} impacto. {case.explanation}\n'
            f'CyberWatch: {STATUS[status]}. Avaliação da regra: '
            f'{rule_result(case.impact, status == "alerta_sobrecarga")}.'
        )
        submit.state(["disabled"])
        for radio in radios:
            radio.state(["disabled"])
        redraw()

    submit = ttk.Button(controls, text="Revelar resposta", command=reveal)
    submit.pack(side="left", padx=7)

    replay = Replay(len(rows), frame.after, frame.after_cancel, update_view)
    play_btn = ttk.Button(playback, text="Reproduzir", command=lambda: run(replay.play))
    pause_btn = ttk.Button(playback, text="Pausar", command=replay.pause)
    step_btn = ttk.Button(playback, text="Avançar 1 minuto", command=lambda: run(replay.step))
    for button in (play_btn, pause_btn, step_btn):
        button.pack(side="left", padx=(0, 5))
    frame.bind("<Unmap>", lambda _event: replay.pause())
    frame.bind("<Destroy>", lambda _event: replay.close())
    guess.trace_add("write", toggle_submit)
    choice.bind("<<ComboboxSelected>>", reset)
    canvas.bind("<Configure>", redraw)
    reset()
    return frame
