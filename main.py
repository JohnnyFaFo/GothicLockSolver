"""Gothic lock solver — graphical UI."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from lock_solver import GroupedStep, SimulationResult, collapse_steps, solve_lock
from state_store import load_state, save_state


# --- Тема в духе Gothic ---

COLORS = {
    "bg": "#14110f",
    "panel": "#1f1a17",
    "panel_alt": "#2a231e",
    "border": "#4a3f35",
    "text": "#e8dcc8",
    "muted": "#9a8b78",
    "accent": "#c9a227",
    "accent_hover": "#e0b83d",
    "success": "#4f8a5c",
    "danger": "#9b3b3b",
    "neutral": "#4a433c",
    "hole": "#0d0b0a",
    "hole_ring": "#5c4f42",
    "pin": "#d4af37",
    "pin_glow": "#f0d070",
    "matrix_plus": "#2f6b4a",
    "matrix_minus": "#7a2f2f",
    "matrix_zero": "#3a342f",
    "plate_front": "#3d3832",
    "plate_back": "#5a534c",
}


FONTS = {
    "title": ("Segoe UI", 18, "bold"),
    "subtitle": ("Segoe UI", 10),
    "label": ("Segoe UI", 11, "bold"),
    "body": ("Segoe UI", 10),
    "mono": ("Consolas", 10),
    "log": ("Consolas", 9),
    "big": ("Segoe UI", 14, "bold"),
    "pin": ("Segoe UI", 9, "bold"),
    "matrix": ("Consolas", 11, "bold"),
    "matrix_small": ("Consolas", 11, "bold"),
    "tiny": ("Segoe UI", 10),
}

PLATE_HOLE_SIZE = 28
PLATE_HOLE_PAD = 1

HOLE_COUNT = 7
CENTER_INDEX = HOLE_COUNT // 2
MAX_OFFSET = CENTER_INDEX
DEFAULT_PLATE_COUNT = 6


def plate_full_label(plate_number: int, total: int) -> str:
    if plate_number == 1:
        return f"Plate {plate_number} — nearest"
    if plate_number == total:
        return f"Plate {plate_number} — farthest"
    return f"Plate {plate_number}"


def plate_short_label(plate_number: int, total: int) -> str:
    if plate_number == 1:
        return f"{plate_number} near"
    if plate_number == total:
        return f"{plate_number} far"
    return str(plate_number)


def _bind_canvas_scroll(canvas: tk.Canvas) -> None:
    def on_mousewheel(event: tk.Event) -> None:
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def on_enter(_event: tk.Event) -> None:
        canvas.bind_all("<MouseWheel>", on_mousewheel)

    def on_leave(_event: tk.Event) -> None:
        canvas.unbind_all("<MouseWheel>")

    canvas.bind("<Enter>", on_enter)
    canvas.bind("<Leave>", on_leave)


def _setup_scroll_canvas(canvas: tk.Canvas, frame: tk.Frame) -> int:
    window_id = canvas.create_window((0, 0), window=frame, anchor=tk.NW)

    def on_frame_configure(_event: tk.Event) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))

    def on_canvas_configure(event: tk.Event) -> None:
        canvas.itemconfigure(window_id, width=max(event.width - 2, 1))

    frame.bind("<Configure>", on_frame_configure)
    canvas.bind("<Configure>", on_canvas_configure)
    return window_id


def plate_color(depth: int, total: int) -> str:
    if total <= 1:
        return COLORS["plate_front"]
    ratio = depth / (total - 1)
    front = (0x3D, 0x38, 0x32)
    back = (0x5A, 0x53, 0x4C)
    r = int(front[0] + (back[0] - front[0]) * ratio)
    g = int(front[1] + (back[1] - front[1]) * ratio)
    b = int(front[2] + (back[2] - front[2]) * ratio)
    return f"#{r:02x}{g:02x}{b:02x}"

MATRIX_CYCLE = (0, 1, -1)
MATRIX_LABELS = {0: "0", 1: "+1", -1: "−1"}
MATRIX_COLORS = {
    0: COLORS["matrix_zero"],
    1: COLORS["matrix_plus"],
    -1: COLORS["matrix_minus"],
}


def _apply_dark_theme() -> ttk.Style:
    style = ttk.Style()
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure(".", background=COLORS["panel"], foreground=COLORS["text"])
    style.configure("TFrame", background=COLORS["panel"])
    style.configure("TScrollbar", background=COLORS["panel_alt"], troughcolor=COLORS["panel"], borderwidth=0)
    style.configure(
        "Gothic.TNotebook",
        background=COLORS["panel"],
        borderwidth=0,
        tabmargins=(2, 4, 2, 0),
    )
    style.configure(
        "Gothic.TNotebook.Tab",
        background=COLORS["panel_alt"],
        foreground=COLORS["muted"],
        padding=(14, 8),
        font=FONTS["body"],
    )
    style.map(
        "Gothic.TNotebook.Tab",
        background=[("selected", COLORS["border"]), ("active", COLORS["panel_alt"])],
        foreground=[("selected", COLORS["text"]), ("active", COLORS["text"])],
    )
    return style


class GothicButton(tk.Button):
    def __init__(self, master, *, style: str = "default", **kwargs) -> None:
        styles = {
            "default": {
                "bg": COLORS["panel_alt"],
                "fg": COLORS["text"],
                "activebackground": COLORS["border"],
                "activeforeground": COLORS["text"],
            },
            "accent": {
                "bg": COLORS["accent"],
                "fg": "#1a1410",
                "activebackground": COLORS["accent_hover"],
                "activeforeground": "#1a1410",
            },
            "ghost": {
                "bg": COLORS["panel"],
                "fg": COLORS["muted"],
                "activebackground": COLORS["panel_alt"],
                "activeforeground": COLORS["text"],
            },
        }
        palette = styles[style]
        padx = kwargs.pop("padx", 14)
        pady = kwargs.pop("pady", 8)
        super().__init__(
            master,
            relief=tk.FLAT,
            bd=0,
            padx=padx,
            pady=pady,
            cursor="hand2",
            font=FONTS["body"],
            highlightthickness=0,
            **palette,
            **kwargs,
        )


class PlateWidget(tk.Frame):
    """Визуальная пластина с отверстиями и пином."""

    def __init__(
        self,
        master: tk.Misc,
        plate_index: int,
        offset_var: tk.IntVar,
        depth: int = 0,
        total_plates: int = DEFAULT_PLATE_COUNT,
        interactive: bool = True,
        compact: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(master, bg=COLORS["panel"], **kwargs)
        self.plate_index = plate_index
        self.offset_var = offset_var
        self.depth = depth
        self.total_plates = total_plates
        self.interactive = interactive
        self.compact = compact
        self.hole_widgets: list[tk.Canvas] = []

        plate_bg = plate_color(depth, total_plates)
        if compact:
            self._build_compact_row(plate_bg, interactive)
        else:
            self._build_full_layout(plate_bg, interactive)

        self.offset_var.trace_add("write", lambda *_: self._redraw())
        self._redraw()

    def _build_compact_row(self, plate_bg: str, interactive: bool) -> None:
        body = tk.Frame(self, bg=plate_bg, padx=8, pady=4)
        body.pack(fill=tk.X)

        row = tk.Frame(body, bg=plate_bg)
        row.pack(fill=tk.X)

        tk.Label(
            row,
            text=plate_short_label(self.plate_index, self.total_plates),
            bg=plate_bg,
            fg=COLORS["text"],
            font=FONTS["body"],
            width=10,
            anchor=tk.W,
        ).pack(side=tk.LEFT)

        center = tk.Frame(row, bg=plate_bg)
        center.pack(side=tk.LEFT, expand=True)

        if interactive:
            GothicButton(
                center,
                text="◀",
                style="ghost",
                width=2,
                padx=6,
                pady=2,
                command=lambda: self._shift(-1),
            ).pack(side=tk.LEFT, padx=(0, 4))

        holes_row = tk.Frame(center, bg=plate_bg)
        holes_row.pack(side=tk.LEFT)
        for hole_index in range(HOLE_COUNT):
            canvas = tk.Canvas(
                holes_row,
                width=PLATE_HOLE_SIZE,
                height=PLATE_HOLE_SIZE,
                bg=plate_bg,
                highlightthickness=0,
            )
            canvas.pack(side=tk.LEFT, padx=PLATE_HOLE_PAD)
            if interactive:
                canvas.bind(
                    "<Button-1>",
                    lambda _event, idx=hole_index: self._set_offset(idx - CENTER_INDEX),
                )
            self.hole_widgets.append(canvas)

        if interactive:
            GothicButton(
                center,
                text="▶",
                style="ghost",
                width=2,
                padx=6,
                pady=2,
                command=lambda: self._shift(1),
            ).pack(side=tk.LEFT, padx=(4, 0))

        self.offset_label = tk.Label(
            row,
            text="center",
            bg=plate_bg,
            fg=COLORS["accent"],
            font=FONTS["mono"],
            width=12,
            anchor=tk.E,
        )
        self.offset_label.pack(side=tk.RIGHT)

    def _build_full_layout(self, plate_bg: str, interactive: bool) -> None:
        body = tk.Frame(self, bg=plate_bg, padx=10, pady=8)
        body.pack(fill=tk.X)

        header = tk.Frame(body, bg=plate_bg)
        header.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            header,
            text=plate_full_label(self.plate_index, self.total_plates),
            bg=plate_bg,
            fg=COLORS["text"],
            font=FONTS["label"],
        ).pack(side=tk.LEFT)

        self.offset_label = tk.Label(
            header,
            text="center",
            bg=plate_bg,
            fg=COLORS["accent"],
            font=FONTS["mono"],
        )
        self.offset_label.pack(side=tk.RIGHT)

        holes_row = tk.Frame(body, bg=plate_bg)
        holes_row.pack()

        for hole_index in range(HOLE_COUNT):
            canvas = tk.Canvas(
                holes_row,
                width=22,
                height=22,
                bg=plate_bg,
                highlightthickness=0,
            )
            canvas.pack(side=tk.LEFT, padx=2)
            if interactive:
                canvas.bind(
                    "<Button-1>",
                    lambda _event, idx=hole_index: self._set_offset(idx - CENTER_INDEX),
                )
            self.hole_widgets.append(canvas)

        if interactive:
            controls = tk.Frame(body, bg=plate_bg)
            controls.pack(fill=tk.X, pady=(8, 0))

            GothicButton(
                controls,
                text="◀",
                style="ghost",
                width=3,
                command=lambda: self._shift(-1),
            ).pack(side=tk.LEFT)

            tk.Label(
                controls,
                text="click a hole or use arrows",
                bg=plate_bg,
                fg=COLORS["muted"],
                font=FONTS["subtitle"],
            ).pack(side=tk.LEFT, expand=True)

            GothicButton(
                controls,
                text="▶",
                style="ghost",
                width=3,
                command=lambda: self._shift(1),
            ).pack(side=tk.RIGHT)

    def _shift(self, delta: int) -> None:
        value = self.offset_var.get() + delta
        self.offset_var.set(max(-MAX_OFFSET, min(MAX_OFFSET, value)))

    def _set_offset(self, value: int) -> None:
        self.offset_var.set(max(-MAX_OFFSET, min(MAX_OFFSET, value)))

    def _redraw(self) -> None:
        offset = self.offset_var.get()
        pin_index = CENTER_INDEX + offset

        if offset == 0:
            self.offset_label.configure(text="center (0)")
        elif offset > 0:
            self.offset_label.configure(text=f"+{offset} right")
        else:
            self.offset_label.configure(text=f"{offset} left")

        for index, canvas in enumerate(self.hole_widgets):
            canvas.delete("all")
            size = PLATE_HOLE_SIZE if self.compact else 22
            x, y = size // 2, size // 2
            r = 10 if self.compact else 8
            pin_r = 4 if self.compact else 4
            is_center = index == CENTER_INDEX
            is_pin = index == pin_index

            ring = COLORS["accent"] if is_center else COLORS["hole_ring"]
            fill = COLORS["hole"]
            ring_w = 2 if self.compact else 2
            canvas.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=ring, width=ring_w)

            if is_pin:
                canvas.create_oval(
                    x - pin_r,
                    y - pin_r,
                    x + pin_r,
                    y + pin_r,
                    fill=COLORS["pin"],
                    outline=COLORS["pin_glow"],
                    width=1,
                )


class MatrixCell(tk.Button):
    """Ячейка матрицы влияния — клик переключает значение."""

    def __init__(
        self,
        master: tk.Misc,
        row: int,
        col: int,
        on_change=None,
        **kwargs,
    ) -> None:
        self.row = row
        self.col = col
        self.on_change = on_change
        self.value = 1 if row == col else 0
        super().__init__(
            master,
            text=MATRIX_LABELS[self.value],
            width=4,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            font=FONTS["matrix_small"],
            padx=2,
            pady=2,
            command=self._cycle,
            **kwargs,
        )
        self._apply_style()

    def _apply_style(self) -> None:
        fg = COLORS["text"] if self.value != 0 else COLORS["muted"]
        highlight = COLORS["accent"] if self.row == self.col else COLORS["border"]
        self.configure(
            bg=MATRIX_COLORS[self.value],
            fg=fg,
            activebackground=MATRIX_COLORS[self.value],
            activeforeground=fg,
            highlightbackground=highlight,
            highlightthickness=1 if self.row == self.col else 0,
        )

    def _cycle(self) -> None:
        index = MATRIX_CYCLE.index(self.value)
        self.value = MATRIX_CYCLE[(index + 1) % len(MATRIX_CYCLE)]
        self.configure(text=MATRIX_LABELS[self.value])
        self._apply_style()
        if self.on_change:
            self.on_change()

    def set_value(self, value: int) -> None:
        self.value = value
        self.configure(text=MATRIX_LABELS[value])
        self._apply_style()

    def get_value(self) -> int:
        return self.value


class SolutionCard(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        step_number: int,
        step: GroupedStep,
        total_plates: int = DEFAULT_PLATE_COUNT,
    ) -> None:
        bg = COLORS["panel_alt"]
        super().__init__(master, bg=bg, padx=14, pady=12, highlightbackground=COLORS["border"], highlightthickness=1)

        tk.Label(
            self,
            text=f"Step {step_number}. {plate_full_label(step.plate, total_plates)}",
            bg=bg,
            fg=COLORS["muted"],
            font=FONTS["subtitle"],
        ).pack(anchor=tk.W)

        color = COLORS["success"] if step.game_direction == "right" else COLORS["danger"]
        if step.count <= 12:
            arrow_text = step.game_arrow * step.count
        else:
            arrow_text = f"{step.game_arrow} ×{step.count}"

        tk.Label(
            self,
            text=arrow_text,
            bg=bg,
            fg=color,
            font=("Consolas", 22, "bold"),
        ).pack(anchor=tk.W, pady=(2, 0))

        if step.count == 1:
            action_text = f"In game: once {step.game_direction}"
        else:
            action_text = f"In game: {step.count} times {step.game_direction}"

        tk.Label(
            self,
            text=action_text,
            bg=bg,
            fg=COLORS["text"],
            font=FONTS["body"],
        ).pack(anchor=tk.W)

        tk.Label(
            self,
            text="(press the shown button on this plate)",
            bg=bg,
            fg=COLORS["muted"],
            font=FONTS["subtitle"],
        ).pack(anchor=tk.W)


class LockSolverApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Gothic Lock Solver")
        self.root.configure(bg=COLORS["bg"])
        self.root.minsize(1280, 860)
        self.root.geometry("1440x920")

        self.plate_count_var = tk.IntVar(value=DEFAULT_PLATE_COUNT)
        self.offset_vars: list[tk.IntVar] = []
        self.plate_widgets: list[PlateWidget] = []
        self.sim_offset_vars: list[tk.IntVar] = []
        self.sim_plate_widgets: list[PlateWidget] = []
        self.matrix_cells: list[list[MatrixCell]] = []
        self.status_var = tk.StringVar(value="Set pin positions and influence matrix.")
        self._simulation_job: str | None = None
        self._save_after_id: str | None = None
        self._saved_state = load_state()
        self._log_lines: list[str] = ["Log empty. Press Solve lock."]
        self._log_text: tk.Text | None = None
        self._ttk_style = _apply_dark_theme()

        if self._saved_state and "plate_count" in self._saved_state:
            self.plate_count_var.set(int(self._saved_state["plate_count"]))

        self._build_ui()
        self._rebuild_plates()
        self._rebuild_sim_plates()
        self._rebuild_matrix()
        self._apply_saved_state()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self._build_header()

        body = tk.Frame(self.root, bg=COLORS["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 8))
        body.columnconfigure(0, weight=1, uniform="main")
        body.columnconfigure(1, weight=1, uniform="main")
        body.rowconfigure(0, weight=1)

        self._build_left_panel(body)
        self._build_solution_panel(body)
        self._build_status_bar()

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=COLORS["panel"], padx=16, pady=14)
        header.pack(fill=tk.X)

        title_block = tk.Frame(header, bg=COLORS["panel"])
        title_block.pack(side=tk.LEFT)

        tk.Label(
            title_block,
            text="Gothic Lock Solver",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONTS["title"],
        ).pack(anchor=tk.W)

        tk.Label(
            title_block,
            text="Set pins, define plate influence — get the exact move sequence",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONTS["subtitle"],
        ).pack(anchor=tk.W, pady=(2, 0))

        actions = tk.Frame(header, bg=COLORS["panel"])
        actions.pack(side=tk.RIGHT)

        plate_box = tk.Frame(actions, bg=COLORS["panel"])
        plate_box.pack(side=tk.LEFT, padx=(0, 12))
        tk.Label(plate_box, text="Plates", bg=COLORS["panel"], fg=COLORS["muted"], font=FONTS["subtitle"]).pack()
        spin = tk.Spinbox(
            plate_box,
            from_=1,
            to=8,
            width=4,
            textvariable=self.plate_count_var,
            command=self._on_plate_count_change,
            font=FONTS["body"],
            justify=tk.CENTER,
        )
        spin.pack()
        spin.bind("<Return>", lambda _event: self._on_plate_count_change())
        spin.bind("<FocusOut>", lambda _event: self._on_plate_count_change())

        GothicButton(actions, text="Reset", style="ghost", command=self._reset_all).pack(side=tk.LEFT, padx=4)
        GothicButton(actions, text="Example", style="ghost", command=self._load_example).pack(side=tk.LEFT, padx=4)
        GothicButton(actions, text="Solve lock", style="accent", command=self._solve).pack(side=tk.LEFT, padx=4)

    def _build_left_panel(self, parent: tk.Frame) -> None:
        panel = tk.Frame(parent, bg=COLORS["bg"])
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        panel.rowconfigure(0, weight=0)
        panel.rowconfigure(1, weight=1)
        panel.columnconfigure(0, weight=1)

        matrix_panel = tk.Frame(
            panel, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1
        )
        matrix_panel.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        matrix_top = tk.Frame(matrix_panel, bg=COLORS["panel"], padx=10, pady=6)
        matrix_top.pack(fill=tk.X)

        title_row = tk.Frame(matrix_top, bg=COLORS["panel"])
        title_row.pack(fill=tk.X)
        tk.Label(
            title_row,
            text="Influence matrix",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONTS["body"],
        ).pack(side=tk.LEFT)

        legend = tk.Frame(title_row, bg=COLORS["panel"])
        legend.pack(side=tk.RIGHT)
        for value, label in ((1, "+1"), (0, "0"), (-1, "−1")):
            tk.Label(
                legend,
                text=f" {MATRIX_LABELS[value]} ",
                bg=MATRIX_COLORS[value],
                fg=COLORS["text"] if value != 0 else COLORS["muted"],
                font=FONTS["tiny"],
                padx=3,
                pady=1,
            ).pack(side=tk.LEFT, padx=(4, 0))

        tk.Label(
            matrix_top,
            text="Plate shift when pressing RIGHT in game (pin moves opposite)",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONTS["tiny"],
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(3, 0))

        self.matrix_container = tk.Frame(matrix_panel, bg=COLORS["panel"], padx=6)
        self.matrix_container.pack(fill=tk.X, pady=(4, 6))

        position_panel = tk.Frame(
            panel, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1
        )
        position_panel.grid(row=1, column=0, sticky="nsew")
        position_panel.rowconfigure(0, weight=1)
        position_panel.columnconfigure(0, weight=1)

        self.position_notebook = ttk.Notebook(position_panel, style="Gothic.TNotebook")
        self.position_notebook.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        initial_tab = tk.Frame(self.position_notebook, bg=COLORS["panel"])
        sim_tab = tk.Frame(self.position_notebook, bg=COLORS["panel"])
        self.position_notebook.add(initial_tab, text="Initial position")
        self.position_notebook.add(sim_tab, text="Simulator")

        initial_tab.rowconfigure(0, weight=1)
        initial_tab.columnconfigure(0, weight=1)

        plates_wrap = tk.Frame(initial_tab, bg=COLORS["panel"])
        plates_wrap.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        plates_wrap.rowconfigure(0, weight=1)
        plates_wrap.columnconfigure(0, weight=1)

        self.plates_canvas = tk.Canvas(plates_wrap, bg=COLORS["panel"], highlightthickness=0)
        plates_scroll = ttk.Scrollbar(plates_wrap, orient=tk.VERTICAL, command=self.plates_canvas.yview)
        self.plates_frame = tk.Frame(self.plates_canvas, bg=COLORS["panel"], padx=2, pady=2)
        _setup_scroll_canvas(self.plates_canvas, self.plates_frame)
        self.plates_canvas.configure(yscrollcommand=plates_scroll.set)
        self.plates_canvas.grid(row=0, column=0, sticky="nsew")
        plates_scroll.grid(row=0, column=1, sticky="ns")
        _bind_canvas_scroll(self.plates_canvas)

        sim_tab.rowconfigure(1, weight=1)
        sim_tab.columnconfigure(0, weight=1)
        sim_header = tk.Frame(sim_tab, bg=COLORS["panel"], padx=6)
        sim_header.grid(row=0, column=0, sticky="ew", pady=(4, 0))
        self.sim_status_label = tk.Label(
            sim_header,
            text="After Solve lock, step verification plays here",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONTS["tiny"],
            justify=tk.LEFT,
        )
        self.sim_status_label.pack(anchor=tk.W)

        sim_wrap = tk.Frame(sim_tab, bg=COLORS["panel"])
        sim_wrap.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        sim_wrap.rowconfigure(0, weight=1)
        sim_wrap.columnconfigure(0, weight=1)

        self.sim_canvas = tk.Canvas(sim_wrap, bg=COLORS["panel"], highlightthickness=0)
        sim_scroll = ttk.Scrollbar(sim_wrap, orient=tk.VERTICAL, command=self.sim_canvas.yview)
        self.sim_frame = tk.Frame(self.sim_canvas, bg=COLORS["panel"], padx=2, pady=2)
        _setup_scroll_canvas(self.sim_canvas, self.sim_frame)
        self.sim_canvas.configure(yscrollcommand=sim_scroll.set)
        self.sim_canvas.grid(row=0, column=0, sticky="nsew")
        sim_scroll.grid(row=0, column=1, sticky="ns")
        _bind_canvas_scroll(self.sim_canvas)

    def _build_solution_panel(self, parent: tk.Frame) -> None:
        panel = tk.Frame(parent, bg=COLORS["bg"])
        panel.grid(row=0, column=1, sticky="nsew")
        panel.rowconfigure(0, weight=1)
        panel.columnconfigure(0, weight=3, uniform="right")
        panel.columnconfigure(1, weight=2, uniform="right")

        solution_panel = tk.Frame(
            panel, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1
        )
        solution_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        solution_panel.rowconfigure(1, weight=1)
        solution_panel.columnconfigure(0, weight=1)

        sol_top = tk.Frame(solution_panel, bg=COLORS["panel"], padx=14, pady=10)
        sol_top.grid(row=0, column=0, sticky="ew")
        tk.Label(sol_top, text="Solution", bg=COLORS["panel"], fg=COLORS["text"], font=FONTS["label"]).pack(
            anchor=tk.W
        )
        self.solution_hint = tk.Label(
            sol_top,
            text="Press Solve lock to see moves",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONTS["subtitle"],
            wraplength=360,
            justify=tk.LEFT,
        )
        self.solution_hint.pack(anchor=tk.W, pady=(4, 0))

        solution_scroll_wrap = tk.Frame(solution_panel, bg=COLORS["panel"])
        solution_scroll_wrap.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.solution_canvas = tk.Canvas(solution_scroll_wrap, bg=COLORS["panel"], highlightthickness=0)
        sol_scroll = ttk.Scrollbar(solution_scroll_wrap, orient=tk.VERTICAL, command=self.solution_canvas.yview)
        self.solution_frame = tk.Frame(self.solution_canvas, bg=COLORS["panel"])
        _setup_scroll_canvas(self.solution_canvas, self.solution_frame)
        self.solution_canvas.configure(yscrollcommand=sol_scroll.set)
        self.solution_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sol_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        log_panel = tk.Frame(
            panel, bg=COLORS["panel"], highlightbackground=COLORS["border"], highlightthickness=1
        )
        log_panel.grid(row=0, column=1, sticky="nsew")
        log_panel.rowconfigure(1, weight=1)
        log_panel.columnconfigure(0, weight=1)

        log_top = tk.Frame(log_panel, bg=COLORS["panel"], padx=12, pady=10)
        log_top.grid(row=0, column=0, sticky="ew")
        tk.Label(log_top, text="Log", bg=COLORS["panel"], fg=COLORS["text"], font=FONTS["label"]).pack(anchor=tk.W)
        tk.Label(
            log_top,
            text="Step-by-step simulation trace",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONTS["subtitle"],
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(4, 0))

        log_wrap = tk.Frame(log_panel, bg=COLORS["panel"], padx=8)
        log_wrap.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        self._log_text = tk.Text(
            log_wrap,
            wrap=tk.WORD,
            font=FONTS["log"],
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief=tk.FLAT,
            padx=8,
            pady=8,
        )
        log_scroll = ttk.Scrollbar(log_wrap, orient=tk.VERTICAL, command=self._log_text.yview)
        self._log_text.configure(yscrollcommand=log_scroll.set, state=tk.DISABLED)
        self._log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._refresh_log_display()

    def _build_status_bar(self) -> None:
        bar = tk.Frame(self.root, bg=COLORS["panel_alt"], padx=16, pady=8)
        bar.pack(fill=tk.X)
        tk.Label(
            bar,
            textvariable=self.status_var,
            bg=COLORS["panel_alt"],
            fg=COLORS["muted"],
            font=FONTS["subtitle"],
            anchor=tk.W,
        ).pack(fill=tk.X)

    def _safe_plate_count(self) -> int:
        try:
            count = int(self.plate_count_var.get())
        except (tk.TclError, ValueError):
            count = 4
        return max(1, min(8, count))

    def _on_plate_count_change(self) -> None:
        count = self._safe_plate_count()
        self.plate_count_var.set(count)
        self._rebuild_plates()
        self._rebuild_sim_plates()
        self._rebuild_matrix()

    def _clear_children(self, widget: tk.Widget) -> None:
        for child in widget.winfo_children():
            child.destroy()

    def _rebuild_plates(self) -> None:
        count = self._safe_plate_count()
        old_offsets = [var.get() for var in self.offset_vars]
        self._clear_children(self.plates_frame)
        self.offset_vars = []
        self.plate_widgets = []

        for index in range(count):
            var = tk.IntVar(value=old_offsets[index] if index < len(old_offsets) else 0)
            var.trace_add("write", lambda *_args: self._schedule_save())
            self.offset_vars.append(var)
            widget = PlateWidget(
                self.plates_frame,
                plate_index=index + 1,
                offset_var=var,
                depth=index,
                total_plates=count,
                compact=True,
            )
            widget.pack(fill=tk.X, padx=4, pady=3)
            self.plate_widgets.append(widget)
        self.plates_canvas.update_idletasks()
        self.plates_canvas.configure(scrollregion=self.plates_canvas.bbox("all"))

    def _rebuild_sim_plates(self) -> None:
        count = self._safe_plate_count()
        old_offsets = [var.get() for var in self.sim_offset_vars]
        self._clear_children(self.sim_frame)
        self.sim_offset_vars = []
        self.sim_plate_widgets = []

        for index in range(count):
            source = self.offset_vars[index].get() if index < len(self.offset_vars) else 0
            value = old_offsets[index] if index < len(old_offsets) else source
            var = tk.IntVar(value=value)
            self.sim_offset_vars.append(var)
            widget = PlateWidget(
                self.sim_frame,
                plate_index=index + 1,
                offset_var=var,
                depth=index,
                total_plates=count,
                interactive=False,
                compact=True,
            )
            widget.pack(fill=tk.X, padx=4, pady=3)
            self.sim_plate_widgets.append(widget)
        self.sim_canvas.update_idletasks()
        self.sim_canvas.configure(scrollregion=self.sim_canvas.bbox("all"))

    def _rebuild_matrix(self) -> None:
        count = self._safe_plate_count()
        old_values: list[list[int]] = []
        if self.matrix_cells:
            old_values = [[cell.get_value() for cell in row] for row in self.matrix_cells]

        self._clear_children(self.matrix_container)
        self.matrix_cells = []

        tk.Label(self.matrix_container, text="", bg=COLORS["panel"], width=7).grid(row=0, column=0)
        for col in range(count):
            tk.Label(
                self.matrix_container,
                text=plate_short_label(col + 1, count),
                bg=COLORS["panel"],
                fg=COLORS["accent"],
                font=FONTS["tiny"],
            ).grid(row=0, column=col + 1, padx=2, pady=2)

        for row in range(count):
            tk.Label(
                self.matrix_container,
                text=plate_short_label(row + 1, count),
                bg=COLORS["panel"],
                fg=COLORS["text"],
                font=FONTS["tiny"],
                anchor=tk.W,
            ).grid(row=row + 1, column=0, sticky=tk.W, padx=(0, 3), pady=2)

            row_cells: list[MatrixCell] = []
            for col in range(count):
                cell = MatrixCell(
                    self.matrix_container,
                    row=row,
                    col=col,
                    on_change=self._schedule_save,
                )
                if row < len(old_values) and col < len(old_values[row]):
                    cell.set_value(old_values[row][col])
                cell.grid(row=row + 1, column=col + 1, padx=2, pady=2)
                row_cells.append(cell)
            self.matrix_cells.append(row_cells)

    def _get_offsets(self) -> list[int]:
        return [var.get() for var in self.offset_vars]

    def _get_matrix(self) -> list[list[int]]:
        return [[cell.get_value() for cell in row] for row in self.matrix_cells]

    def _collect_state(self) -> dict:
        return {
            "plate_count": self._safe_plate_count(),
            "offsets": self._get_offsets(),
            "matrix": self._get_matrix(),
        }

    def _schedule_save(self) -> None:
        if self._save_after_id is not None:
            self.root.after_cancel(self._save_after_id)
        self._save_after_id = self.root.after(400, self._persist_state)

    def _persist_state(self) -> None:
        self._save_after_id = None
        try:
            save_state(self._collect_state())
        except OSError:
            pass

    def _apply_saved_state(self) -> None:
        if not self._saved_state:
            return

        offsets = self._saved_state.get("offsets", [])
        for var, value in zip(self.offset_vars, offsets):
            try:
                var.set(int(value))
            except (tk.TclError, TypeError, ValueError):
                continue

        matrix = self._saved_state.get("matrix", [])
        for row, row_values in zip(self.matrix_cells, matrix):
            for cell, value in zip(row, row_values):
                try:
                    cell.set_value(int(value))
                except (TypeError, ValueError):
                    continue

        self._rebuild_sim_plates()
        self.status_var.set("Loaded saved positions and matrix.")
        self._saved_state = None

    def _on_close(self) -> None:
        self._cancel_simulation_animation()
        self._persist_state()
        self.root.destroy()

    def _set_debug_log(self, lines: list[str]) -> None:
        self._log_lines = lines
        self._refresh_log_display()

    def _refresh_log_display(self) -> None:
        if self._log_text is None:
            return
        self._log_text.configure(state=tk.NORMAL)
        self._log_text.delete("1.0", tk.END)
        self._log_text.insert(tk.END, "\n".join(self._log_lines))
        self._log_text.configure(state=tk.DISABLED)
        self._log_text.see(tk.END)

    def _format_simulation_logs(self, simulation: SimulationResult | None) -> list[str]:
        if simulation is None:
            return ["Simulation did not run."]
        lines: list[str] = []
        for entry in simulation.logs:
            prefix = "OK " if entry.success else "ERR"
            lines.append(f"[{prefix}] {entry.message}")
        return lines

    def _cancel_simulation_animation(self) -> None:
        if self._simulation_job is not None:
            self.root.after_cancel(self._simulation_job)
            self._simulation_job = None

    def _reset_simulation_view(self, initial: list[int]) -> None:
        self._cancel_simulation_animation()
        for var, value in zip(self.sim_offset_vars, initial):
            var.set(value)
        self.sim_status_label.configure(
            text="Simulation reset to initial position",
            fg=COLORS["muted"],
        )

    def _play_simulation(
        self,
        simulation: SimulationResult,
        initial: list[int],
    ) -> None:
        self._cancel_simulation_animation()
        self.position_notebook.select(1)
        for var, value in zip(self.sim_offset_vars, initial):
            var.set(value)

        frames = [log for log in simulation.logs if log.positions_after is not None]
        if not frames:
            return

        def show_frame(index: int = 0) -> None:
            if index >= len(frames):
                if simulation.success:
                    self.sim_status_label.configure(
                        text="Simulation OK — all pins centered",
                        fg=COLORS["success"],
                    )
                else:
                    self.sim_status_label.configure(
                        text=f"Simulation stopped at step {simulation.failed_at_step}",
                        fg=COLORS["danger"],
                    )
                self._simulation_job = None
                return

            log_entry = frames[index]
            for var, value in zip(self.sim_offset_vars, log_entry.positions_after or []):
                var.set(value)

            color = COLORS["success"] if log_entry.success else COLORS["danger"]
            short_message = (
                log_entry.message if len(log_entry.message) < 90 else log_entry.message[:87] + "..."
            )
            self.sim_status_label.configure(
                text=f"[{log_entry.step_number}] {short_message}",
                fg=color,
            )
            self._simulation_job = self.root.after(700, lambda: show_frame(index + 1))

        show_frame(0)

    def _show_solution(
        self,
        ordered_steps: list,
        simulation: SimulationResult | None,
        initial: list[int],
    ) -> None:
        self._clear_children(self.solution_frame)

        if not ordered_steps:
            banner = tk.Frame(self.solution_frame, bg=COLORS["success"], padx=12, pady=10)
            banner.pack(fill=tk.X, pady=(0, 8))
            tk.Label(
                banner,
                text="Lock already open — all pins centered",
                bg=COLORS["success"],
                fg=COLORS["text"],
                font=FONTS["body"],
            ).pack(anchor=tk.W)
        else:
            grouped_steps = collapse_steps(ordered_steps)
            for index, step in enumerate(grouped_steps, start=1):
                card = SolutionCard(
                    self.solution_frame,
                    step_number=index,
                    step=step,
                    total_plates=len(self.offset_vars),
                )
                card.pack(fill=tk.X, pady=4)

            note = tk.Label(
                self.solution_frame,
                text="Buttons match in-game: RIGHT / LEFT",
                bg=COLORS["panel"],
                fg=COLORS["accent"],
                font=FONTS["subtitle"],
            )
            note.pack(anchor=tk.W, pady=(8, 0))

        if simulation and simulation.success:
            grouped_count = len(collapse_steps(ordered_steps)) if ordered_steps else 0
            press_count = len(ordered_steps)
            self.solution_hint.configure(
                text=(
                    f"Verified by simulator — {grouped_count} step(s), "
                    f"{press_count} button press(es)"
                ),
                fg=COLORS["success"],
            )
        else:
            self.solution_hint.configure(
                text="Simulation error — see log on the right",
                fg=COLORS["danger"],
            )

        self._set_debug_log(self._format_simulation_logs(simulation))
        self._play_simulation(simulation, initial) if simulation else self._reset_simulation_view(initial)

    def _show_solution_error(
        self,
        message: str,
        simulation: SimulationResult | None = None,
        initial: list[int] | None = None,
    ) -> None:
        self._clear_children(self.solution_frame)
        banner = tk.Frame(self.solution_frame, bg=COLORS["danger"], padx=12, pady=10)
        banner.pack(fill=tk.X)
        tk.Label(
            banner,
            text=message,
            bg=COLORS["danger"],
            fg=COLORS["text"],
            font=FONTS["body"],
            wraplength=700,
            justify=tk.LEFT,
        ).pack(anchor=tk.W)
        self.solution_hint.configure(text="Try changing the matrix or positions", fg=COLORS["danger"])
        if simulation:
            self._set_debug_log(self._format_simulation_logs(simulation))
            if initial is not None:
                self._play_simulation(simulation, initial)
        else:
            self._set_debug_log([f"ERR {message}"])
            if initial is not None:
                self._reset_simulation_view(initial)

    def _solve(self) -> None:
        initial = self._get_offsets()
        matrix = self._get_matrix()
        result = solve_lock(initial, matrix, [0] * len(initial), slot_count=HOLE_COUNT)

        if not result.success:
            self._show_solution_error(result.message, result.simulation, initial)
            self.status_var.set(result.message)
            return

        self._show_solution(result.ordered_steps, result.simulation, initial)
        self._persist_state()
        grouped = collapse_steps(result.ordered_steps)
        self.status_var.set(
            f"Verified: {len(grouped)} step(s), {len(result.ordered_steps)} press(es). In-game buttons."
        )

    def _reset_all(self) -> None:
        self._cancel_simulation_animation()
        for var in self.offset_vars:
            var.set(0)
        self._rebuild_matrix()
        self._rebuild_sim_plates()
        self._clear_children(self.solution_frame)
        self.solution_hint.configure(
            text="Press Solve lock to see moves",
            fg=COLORS["muted"],
        )
        self.sim_status_label.configure(
            text="After Solve lock, step verification plays here",
            fg=COLORS["muted"],
        )
        self._set_debug_log(["Log cleared."])
        self._persist_state()
        self.status_var.set("All values reset.")

    def _load_example(self) -> None:
        self.plate_count_var.set(DEFAULT_PLATE_COUNT)
        self._rebuild_plates()
        self._rebuild_matrix()

        example_offsets = [0, 2, -2, -1, 1, 2]
        for var, value in zip(self.offset_vars, example_offsets):
            var.set(value)

        size = DEFAULT_PLATE_COUNT
        example_matrix = [
            [1 if row == col else (-1 if col == row - 1 else 0) for col in range(size)]
            for row in range(size)
        ]
        for row, row_values in zip(self.matrix_cells, example_matrix):
            for cell, value in zip(row, row_values):
                cell.set_value(value)

        self._solve()
        self.status_var.set(f"Loaded example with {DEFAULT_PLATE_COUNT} plates.")


def main() -> None:
    root = tk.Tk()
    try:
        root.iconbitmap(default="")
    except tk.TclError:
        pass
    LockSolverApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
