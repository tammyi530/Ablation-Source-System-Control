"""Tkinter window for the ablation source control."""

import tkinter as tk


class App:
    def __init__(self, root, ctrl, title):
        self.root = root
        self.ctrl = ctrl
        root.title(title)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<Escape>", lambda e: ctrl.stop())

        pad = {"padx": 8, "pady": 4}

        # --- status ---
        st = tk.LabelFrame(root, text="Status")
        st.pack(fill="x", **pad)
        self.mode_lbl = tk.Label(st, text="", font=("Sans", 14, "bold"))
        self.mode_lbl.grid(row=0, column=0, columnspan=4, sticky="w", **pad)

        tk.Label(st, text="Left switch").grid(row=1, column=0, sticky="w", **pad)
        self.left_led = tk.Label(st, text="  ", width=3, relief="sunken")
        self.left_led.grid(row=1, column=1, **pad)
        tk.Label(st, text="Right switch").grid(row=1, column=2, sticky="w", **pad)
        self.right_led = tk.Label(st, text="  ", width=3, relief="sunken")
        self.right_led.grid(row=1, column=3, **pad)

        self.info_lbl = tk.Label(st, text="", anchor="w", justify="left")
        self.info_lbl.grid(row=2, column=0, columnspan=4, sticky="w", **pad)
        self.err_lbl = tk.Label(st, text="", fg="red", wraplength=420, justify="left")
        self.err_lbl.grid(row=3, column=0, columnspan=4, sticky="w", **pad)

        # --- main buttons ---
        btns = tk.Frame(root)
        btns.pack(fill="x", **pad)
        tk.Button(btns, text="START scan", bg="#3a3", fg="white", font=("Sans", 12, "bold"),
                  command=lambda: ctrl.start_scan(self.start_dir.get()), width=12
                  ).pack(side="left", **pad)
        tk.Button(btns, text="STOP (Esc)", bg="#c22", fg="white", font=("Sans", 12, "bold"),
                  command=ctrl.stop, width=12).pack(side="left", **pad)
        tk.Button(btns, text="Reset error", command=ctrl.reset_error).pack(side="left", **pad)

        # --- start direction for the first stroke ---
        sd = tk.Frame(root)
        sd.pack(fill="x", **pad)
        tk.Label(sd, text="Start direction:").pack(side="left", **pad)
        self.start_dir = tk.StringVar(value=ctrl.cfg.start_direction)
        tk.Radiobutton(sd, text="◀ left", variable=self.start_dir, value="left").pack(side="left")
        tk.Radiobutton(sd, text="right ▶", variable=self.start_dir, value="right").pack(side="left")

        # --- speeds ---
        sp = tk.LabelFrame(root, text="Speed (%)")
        sp.pack(fill="x", **pad)
        s = ctrl.status()
        self.rot_scale = tk.Scale(sp, from_=0, to=100, orient="horizontal", label="Rotation",
                                  length=360, command=lambda v: ctrl.set_speeds(rotation=v))
        self.rot_scale.set(s["rotation_speed"])
        self.rot_scale.pack(**pad)
        self.trans_scale = tk.Scale(sp, from_=0, to=100, orient="horizontal", label="Translation",
                                    length=360, command=lambda v: ctrl.set_speeds(translation=v))
        self.trans_scale.set(s["translation_speed"])
        self.trans_scale.pack(**pad)

        # --- manual ---
        man = tk.LabelFrame(root, text="Manual (only when stopped)")
        man.pack(fill="x", **pad)
        tk.Button(man, text="◀ Jog left", command=lambda: ctrl.jog("left")).pack(side="left", **pad)
        tk.Button(man, text="Jog right ▶", command=lambda: ctrl.jog("right")).pack(side="left", **pad)
        self.rot_var = tk.BooleanVar(value=False)
        tk.Checkbutton(man, text="Rotation on", variable=self.rot_var,
                       command=lambda: ctrl.set_rotation_on(self.rot_var.get())).pack(side="left", **pad)

        # --- override: move while IGNORING the limit switches ---
        ov = tk.LabelFrame(root, text="Override – limit switches IGNORED (stop with STOP / Esc)",
                           fg="#c60")
        ov.pack(fill="x", **pad)
        self.ov_enable = tk.BooleanVar(value=False)
        tk.Checkbutton(ov, text="Enable", variable=self.ov_enable,
                       command=self._ov_toggle).pack(side="left", **pad)
        self.ov_left = tk.Button(ov, text="◀ Move left", bg="#f90", state="disabled",
                                 command=lambda: ctrl.start_override("left"))
        self.ov_left.pack(side="left", **pad)
        self.ov_right = tk.Button(ov, text="Move right ▶", bg="#f90", state="disabled",
                                  command=lambda: ctrl.start_override("right"))
        self.ov_right.pack(side="left", **pad)
        limit = ctrl.cfg.override_max_s
        tk.Label(ov, text=f"(auto-stop after {limit:g} s)" if limit > 0 else "(no time limit)"
                 ).pack(side="left", **pad)

        self.refresh()

    def _ov_toggle(self):
        state = "normal" if self.ov_enable.get() else "disabled"
        self.ov_left.config(state=state)
        self.ov_right.config(state=state)
        if not self.ov_enable.get() and self.ctrl.status()["mode"] == "override":
            self.ctrl.stop()

    def refresh(self):
        s = self.ctrl.status()
        colors = {"idle": "gray30", "scan": "green4", "jog": "blue", "override": "#c60",
                  "error": "red"}
        text = {"idle": "STOPPED", "scan": "SCANNING", "jog": "JOGGING",
                "override": "OVERRIDE (switches ignored)", "error": "ERROR"}
        self.mode_lbl.config(text=text[s["mode"]], fg=colors[s["mode"]])
        self.left_led.config(bg="red" if s["left"] else "gray80")
        self.right_led.config(bg="red" if s["right"] else "gray80")
        direction = {"left": "← left", "right": "right →", None: "-"}[s["direction"]]
        self.info_lbl.config(
            text=f"Direction: {direction}    Rotation: {'on' if s['rotation_on'] else 'off'}\n"
                 f"Reversals this scan (since START): {s['scan_reversals']}\n"
                 f"Reversals since program start: {s['strokes']}"
        )
        self.err_lbl.config(text=s["error"])
        if self.rot_var.get() != s["rotation_on"]:
            self.rot_var.set(s["rotation_on"])
        self.root.after(100, self.refresh)

    def on_close(self):
        self.ctrl.shutdown()
        self.root.destroy()


def run(ctrl, title):
    root = tk.Tk()
    App(root, ctrl, title)
    root.mainloop()
