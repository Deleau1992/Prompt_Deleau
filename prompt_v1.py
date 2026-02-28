import json
import os
import sys
import random
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP_TITLE = "Outfit Prompt Builder (ComfyUI-ready, JSON Modular)"
CONFIG_FILE = "config_outfit.json"

# ---------------------------
# Default JSON config (fallback if no file exists yet)
# ---------------------------
DEFAULT_CONFIG = {
    "meta": {"version": "2.2", "notes": "Fallback config"},
    "ui": {
        "default_weight": 1.00,
        "weight_min": 0.00,
        "weight_max": 2.00,
        "weight_step": 0.05,
        "show_weight_for_each_field": True,
        "show_lock_for_each_field": True,
        "multiselect_height": 5,
        "live_preview_default": True,
        "live_preview_debounce_ms": 250,
        "prompt_joiner": ", ",
        "skip_values": ["none", "", None],
        "tag_wrapping": {"enabled": True, "mode": "paren_weight", "example": "(tag:1.2)"},
    },
    "random": {
        "allow_none": False,
        "none_probability": 0.05,
        "multiselect_min": 1,
        "multiselect_max": 3,
        "quality_min": 1,
        "quality_max": 5,
        "respect_locks": True
    },
    "sections_order": ["Outfit Preset"],
    "presets": {"none": {"label": "None", "add_tags": [], "set_fields": {}}},
    "negative_presets": {"neg_none": {"label": "NEG: None", "add_tags": []}},
    "sections": {
        "Outfit Preset": {
            "enable": True,
            "fields": {
                "outfit_preset": {"label": "Outfit Preset", "type": "preset_selector", "source": "presets"},
                "preset_mode": {"label": "Preset Mode", "type": "preset_mode",
                                "options": ["Add preset tags to prompt", "Apply preset to fields (set dropdowns)", "Both (add tags + set fields)"]}
            }
        }
    }
}

# ---------------------------
# Helpers: config load/save
# ---------------------------
def ensure_config_exists(path: str):
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)


def _strip_json_comments(s: str) -> str:
    # Strip // line comments
    s = re.sub(r'^\s*//.*$', '', s, flags=re.MULTILINE)
    # Strip /* block comments */
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.DOTALL)
    return s


def load_config(path: str) -> dict:
    ensure_config_exists(path)
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()
    raw = _strip_json_comments(raw)
    return json.loads(raw)


def open_in_file_explorer(filepath: str):
    folder = os.path.abspath(os.path.dirname(filepath))
    if sys.platform.startswith("win"):
        os.startfile(folder)  # type: ignore
    elif sys.platform.startswith("darwin"):
        os.system(f'open "{folder}"')
    else:
        os.system(f'xdg-open "{folder}"')


# ---------------------------
# Scrollable frame
# ---------------------------
class ScrollableFrame(ttk.Frame):
    def __init__(self, container, *args, **kwargs):
        super().__init__(container, *args, **kwargs)

        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)

        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.canvas.bind("<Configure>", self._on_canvas_configure)

        # Which widget is allowed to scroll (must be clicked/armed)
        # Can be a Listbox OR a TCombobox.
        self._armed_scroll_widget = None

        # Global click arms/disarms
        self.canvas.bind_all("<Button-1>", self._on_global_click, add="+")
        self.canvas.bind_all("<FocusOut>", self._on_focus_out, add="+")

        # Global wheel routing
        self.canvas.bind_all("<MouseWheel>", self._on_global_wheel, add="+")      # Windows
        self.canvas.bind_all("<Button-4>", self._on_global_wheel_linux, add="+")  # Linux up
        self.canvas.bind_all("<Button-5>", self._on_global_wheel_linux, add="+")  # Linux down

    def _on_canvas_configure(self, event):
        self.canvas.itemconfig(self.canvas_window, width=event.width)

    def _is_descendant_of_inner(self, widget) -> bool:
        """True if widget is inside our scrollable inner frame."""
        try:
            w = widget
            for _ in range(60):
                if w == self.inner:
                    return True
                parent_name = w.winfo_parent()
                if not parent_name:
                    return False
                w = w.nametowidget(parent_name)
            return False
        except Exception:
            return False

    def _on_global_click(self, event):
        """
        Arm listboxes + comboboxes only after click.
        - Inner multiselect listboxes: require click
        - Combobox widgets: require click (prevents hover wheel changing selection)
        - Combobox popdown listbox: also require click (already handled by Listbox logic)
        Clicking anything else disarms.
        """
        w = event.widget
        try:
            cls = w.winfo_class() if w is not None else ""
            if cls in ("Listbox", "TCombobox"):
                self._armed_scroll_widget = w
            else:
                self._armed_scroll_widget = None
        except Exception:
            self._armed_scroll_widget = None

    def _on_focus_out(self, event):
        # Disarm when app loses focus to avoid hover-scroll surprise
        self._armed_scroll_widget = None

    # --------- IMPORTANT: bind this to your multiselect listboxes ----------
    def bind_inner_listbox(self, lb: tk.Listbox):
        """
        Call this for EACH multiselect Listbox in your GUI.
        It blocks wheel scrolling unless user clicked that listbox first.
        """
        lb.bind("<Button-1>", lambda e, w=lb: self._arm_scroll_widget(w), add="+")
        lb.bind("<FocusIn>", lambda e, w=lb: self._arm_scroll_widget(w), add="+")

        # Intercept wheel on the listbox itself (critical on Windows)
        lb.bind("<MouseWheel>", self._on_listbox_wheel, add="+")
        lb.bind("<Button-4>", self._on_listbox_wheel_linux, add="+")
        lb.bind("<Button-5>", self._on_listbox_wheel_linux, add="+")

    # --------- NEW: bind this to your comboboxes ----------
    def bind_inner_combobox(self, cb: ttk.Combobox):
        """
        Call this for EACH ttk.Combobox in your GUI.
        It blocks wheel changing selection unless user clicked/focused that combobox first.
        """
        cb.bind("<Button-1>", lambda e, w=cb: self._arm_scroll_widget(w), add="+")
        cb.bind("<FocusIn>", lambda e, w=cb: self._arm_scroll_widget(w), add="+")

        cb.bind("<MouseWheel>", self._on_combobox_wheel, add="+")
        cb.bind("<Button-4>", self._on_combobox_wheel_linux, add="+")
        cb.bind("<Button-5>", self._on_combobox_wheel_linux, add="+")

    def _arm_scroll_widget(self, w):
        self._armed_scroll_widget = w

    def _on_listbox_wheel(self, event):
        """
        This runs on the LISTBOX widget itself.
        If not armed => scroll main canvas instead and block listbox default scroll.
        """
        lb = event.widget
        if lb != self._armed_scroll_widget:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            return "break"
        return None  # allow normal listbox scroll

    def _on_listbox_wheel_linux(self, event):
        lb = event.widget
        if lb != self._armed_scroll_widget:
            if event.num == 4:
                self.canvas.yview_scroll(-1, "units")
            elif event.num == 5:
                self.canvas.yview_scroll(1, "units")
            return "break"
        return None

    # --------- NEW: combobox wheel guards ----------
    def _on_combobox_wheel(self, event):
        cb = event.widget
        if cb != self._armed_scroll_widget:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            return "break"  # prevent combobox from changing value
        return None

    def _on_combobox_wheel_linux(self, event):
        cb = event.widget
        if cb != self._armed_scroll_widget:
            if event.num == 4:
                self.canvas.yview_scroll(-1, "units")
            elif event.num == 5:
                self.canvas.yview_scroll(1, "units")
            return "break"
        return None

    # --------- Global wheel handling (covers combobox popdown listbox) ----------
    def _on_global_wheel(self, event):
        w = event.widget
        try:
            cls = w.winfo_class() if w is not None else ""
            if cls in ("Listbox", "TCombobox"):
                # Only allow if it was clicked/armed.
                if w != self._armed_scroll_widget:
                    self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
                    return "break"
                return None
        except Exception:
            pass

        # Not a listbox/combobox => scroll main canvas
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_global_wheel_linux(self, event):
        w = event.widget
        try:
            cls = w.winfo_class() if w is not None else ""
            if cls in ("Listbox", "TCombobox"):
                if w != self._armed_scroll_widget:
                    if event.num == 4:
                        self.canvas.yview_scroll(-1, "units")
                    elif event.num == 5:
                        self.canvas.yview_scroll(1, "units")
                    return "break"
                return None
        except Exception:
            pass

        if event.num == 4:
            self.canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            self.canvas.yview_scroll(1, "units")


# ---------------------------
# Main App
# ---------------------------
class OutfitPromptApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1120x900")
        self.root.minsize(980, 720)

        self.config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), CONFIG_FILE)
        self.cfg = load_config(self.config_path)

        self.vars: dict[str, tk.Variable] = {}
        self.weight_vars: dict[str, tk.DoubleVar] = {}
        self.lock_vars: dict[str, tk.BooleanVar] = {}
        self.widgets = {}
        self.multi_widgets: dict[str, tk.Listbox] = {}
        self.section_frames = []

        # For each preset_selector field: maps label->key and key->label
        self.preset_maps: dict[str, dict[str, dict[str, str]]] = {}

        ui_cfg = self._get_ui_cfg()
        self.live_preview_var = tk.BooleanVar(value=ui_cfg["live_preview_default"])
        self._lp_job = None

        self._build_ui()

    # ---------------------------
    # Config getters
    # ---------------------------
    def _get_ui_cfg(self):
        ui = self.cfg.get("ui", {})
        tag_wrapping = ui.get("tag_wrapping", {}) if isinstance(ui.get("tag_wrapping", {}), dict) else {}
        return {
            "default_weight": float(ui.get("default_weight", 1.0)),
            "weight_min": float(ui.get("weight_min", 0.0)),
            "weight_max": float(ui.get("weight_max", 2.0)),
            "weight_step": float(ui.get("weight_step", 0.05)),
            "show_weight_for_each_field": bool(ui.get("show_weight_for_each_field", True)),
            "show_lock_for_each_field": bool(ui.get("show_lock_for_each_field", True)),
            "multiselect_height": int(ui.get("multiselect_height", 5)),
            "live_preview_default": bool(ui.get("live_preview_default", True)),
            "live_preview_debounce_ms": int(ui.get("live_preview_debounce_ms", 250)),
            "prompt_joiner": str(ui.get("prompt_joiner", ", ")),
            "skip_values": ui.get("skip_values", ["none", "", None]),
            "tag_wrapping_enabled": bool(tag_wrapping.get("enabled", True)),
            "tag_wrapping_mode": str(tag_wrapping.get("mode", "paren_weight")),
        }

    def _get_random_cfg(self):
        r = self.cfg.get("random", {})
        return {
            "allow_none": bool(r.get("allow_none", False)),
            "none_probability": float(r.get("none_probability", 0.05)),
            "multiselect_min": int(r.get("multiselect_min", 1)),
            "multiselect_max": int(r.get("multiselect_max", 3)),
            "quality_min": int(r.get("quality_min", 1)),
            "quality_max": int(r.get("quality_max", 5)),
            "respect_locks": bool(r.get("respect_locks", True)),
        }

    def _is_skip_value(self, v) -> bool:
        ui_cfg = self._get_ui_cfg()
        skip = ui_cfg["skip_values"]
        if v is None:
            return True
        s = str(v).strip()
        if s == "":
            return True
        # compare case-insensitive against configured skip values
        for x in skip:
            if x is None and v is None:
                return True
            if isinstance(x, str) and s.lower() == x.strip().lower():
                return True
        return False

    # ---------------------------
    # Weighting / tag wrapping
    # ---------------------------
    def apply_weight(self, tag: str, w: float) -> str:
        tag = str(tag).strip()
        if not tag:
            return ""

        ui_cfg = self._get_ui_cfg()
        if not ui_cfg["tag_wrapping_enabled"]:
            return tag

        if abs(w - 1.0) < 1e-6:
            return tag
        if w < 0:
            w = 0.0

        mode = ui_cfg["tag_wrapping_mode"]
        if mode == "paren_weight":
            return f"({tag}:{w:.2f})"

        # fallback
        return f"({tag}:{w:.2f})"

    # ---------------------------
    # Live preview
    # ---------------------------
    def _schedule_live_preview(self):
        if not self.live_preview_var.get():
            return
        ui_cfg = self._get_ui_cfg()
        delay = ui_cfg["live_preview_debounce_ms"]

        if self._lp_job is not None:
            try:
                self.root.after_cancel(self._lp_job)
            except Exception:
                pass
            self._lp_job = None

        self._lp_job = self.root.after(delay, self._run_live_preview)

    def _run_live_preview(self):
        self._lp_job = None
        if self.live_preview_var.get():
            self.generate_prompt()

    def _on_live_preview_toggle(self):
        if self.live_preview_var.get():
            self._schedule_live_preview()

    def _attach_trace(self, tk_var):
        try:
            tk_var.trace_add("write", lambda *_: self._schedule_live_preview())
        except Exception:
            tk_var.trace("w", lambda *_: self._schedule_live_preview())

    def _bind_listbox_preview(self, lb: tk.Listbox):
        lb.bind("<<ListboxSelect>>", lambda e: self._schedule_live_preview())

    # ---------------------------
    # UI build
    # ---------------------------
    def _build_ui(self):
        top = ttk.Frame(self.root, padding=10)
        top.pack(side="top", fill="x")

        ttk.Label(top, text="JSON Modular Outfit → Prompt Builder (ComfyUI-ready)", font=("Segoe UI", 14, "bold")).pack(side="left")

        btns = ttk.Frame(top)
        btns.pack(side="right")

        ttk.Button(btns, text="Reload JSON", command=self.reload_json).pack(side="left", padx=4)
        ttk.Button(btns, text="Open JSON Folder", command=lambda: open_in_file_explorer(self.config_path)).pack(side="left", padx=4)
        ttk.Button(btns, text="Open JSON File…", command=self.open_json_file_dialog).pack(side="left", padx=4)

        search_row = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        search_row.pack(side="top", fill="x")

        ttk.Label(search_row, text="Filter dropdown labels (search):").pack(side="left")
        self.search_var = tk.StringVar(value="")
        ttk.Entry(search_row, textvariable=self.search_var).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(search_row, text="Apply Filter", command=self.apply_filter).pack(side="left", padx=4)
        ttk.Button(search_row, text="Clear Filter", command=self.clear_filter).pack(side="left", padx=4)

        ttk.Separator(search_row, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Checkbutton(
            search_row,
            text="Live preview",
            variable=self.live_preview_var,
            command=self._on_live_preview_toggle
        ).pack(side="left")

        self.scroll = ScrollableFrame(self.root)
        self.scroll.pack(side="top", fill="both", expand=True, padx=10, pady=(0, 10))

        bottom = ttk.Frame(self.root, padding=10)
        bottom.pack(side="bottom", fill="x")

        left_bottom = ttk.Frame(bottom)
        left_bottom.pack(side="left", fill="both", expand=True)

        ttk.Label(left_bottom, text="Positive Prompt:").pack(anchor="w")
        self.pos_text = tk.Text(left_bottom, height=6, wrap="word")
        self.pos_text.pack(fill="x", expand=True, pady=(0, 8))

        ttk.Label(left_bottom, text="Negative Prompt:").pack(anchor="w")
        self.neg_text = tk.Text(left_bottom, height=4, wrap="word")
        self.neg_text.pack(fill="x", expand=True)

        right_bottom = ttk.Frame(bottom)
        right_bottom.pack(side="right", padx=(10, 0))

        ttk.Button(right_bottom, text="Generate Prompt", command=self.generate_prompt).pack(fill="x", pady=3)
        ttk.Button(right_bottom, text="Copy Positive", command=self.copy_positive).pack(fill="x", pady=3)
        ttk.Button(right_bottom, text="Copy Negative", command=self.copy_negative).pack(fill="x", pady=3)
        ttk.Button(right_bottom, text="Copy Both", command=self.copy_both).pack(fill="x", pady=3)

        ttk.Separator(right_bottom, orient="horizontal").pack(fill="x", pady=6)
        ttk.Button(right_bottom, text="🎲 Randomize (Unlocked)", command=self.randomize_unlocked).pack(fill="x", pady=3)
        ttk.Button(right_bottom, text="Clear Selections", command=self.clear_selections).pack(fill="x", pady=3)

        self._build_sections()

        if self.live_preview_var.get():
            self._schedule_live_preview()

    # ---------------------------
    # Preset helpers (new)
    # ---------------------------
    def _get_preset_source_dict(self, source_name: str) -> dict:
        d = self.cfg.get(source_name, {})
        return d if isinstance(d, dict) else {}

    def _build_preset_map_for_field(self, field_key: str, field: dict):
        source_name = field.get("source", "presets")
        filter_prefix = field.get("filter_prefix", None)
        presets = self._get_preset_source_dict(source_name)

        keys = list(presets.keys())
        if isinstance(filter_prefix, str) and filter_prefix:
            keys = [k for k in keys if str(k).startswith(filter_prefix) or k == "none" or k == "neg_none" or k == "neg_none"]
            # (we keep a "none"/neg_none if present)

        # Create labels
        labels = []
        for k in keys:
            label = presets.get(k, {}).get("label", k)
            labels.append(label)

        # Stable sorting by label (nice UX)
        pairs = sorted(zip(labels, keys), key=lambda x: str(x[0]).lower())
        labels_sorted = [p[0] for p in pairs]
        keys_sorted = [p[1] for p in pairs]

        label_to_key = {labels_sorted[i]: keys_sorted[i] for i in range(len(labels_sorted))}
        key_to_label = {keys_sorted[i]: labels_sorted[i] for i in range(len(keys_sorted))}

        self.preset_maps[field_key] = {"label_to_key": label_to_key, "key_to_label": key_to_label, "source": { "name": source_name }}

        # Default label: prefer "none" or "neg_none" if exists, else first label
        default_label = None
        if "none" in presets:
            default_label = presets["none"].get("label", "None")
        if "neg_none" in presets:
            default_label = presets["neg_none"].get("label", default_label or "NEG: None")
        if default_label not in label_to_key and labels_sorted:
            default_label = labels_sorted[0]

        return labels_sorted, default_label

    def _get_selected_preset_key_for_field(self, selector_field_key: str) -> str:
        v = self.vars.get(selector_field_key)
        if not v:
            return "none"
        label = str(v.get())
        m = self.preset_maps.get(selector_field_key, {})
        return m.get("label_to_key", {}).get(label, "none")

    # Finds the "mode field" sitting next to a selector (common patterns)
    def _find_mode_field_for_selector(self, selector_key: str) -> str | None:
        # common naming patterns:
        candidates = [
            "preset_mode",                       # outfit preset section
            f"{selector_key}_mode",              # not used but possible
            selector_key.replace("_preset", "_preset_mode"),
            selector_key.replace("preset", "preset_mode"),
            "positive_preset_mode",
            "negative_preset_mode",
        ]
        for c in candidates:
            if c in self.vars:
                return c
        return None

    def _get_mode_value(self, mode_field_key: str | None) -> str:
        if not mode_field_key or mode_field_key not in self.vars:
            return "Add preset tags to prompt"
        return str(self.vars[mode_field_key].get())

    def _apply_preset_to_fields(self, preset: dict) -> tuple[bool, list[str]]:
        did_any = False
        missing = []
        set_fields = preset.get("set_fields", {}) if isinstance(preset.get("set_fields", {}), dict) else {}
        for field_key, target_value in set_fields.items():
            if self.lock_vars.get(field_key, tk.BooleanVar(value=False)).get():
                continue

            if field_key in self.vars:
                cb = self.widgets.get(field_key)
                if cb is not None:
                    values = list(cb.cget("values"))
                    if target_value in values:
                        self.vars[field_key].set(target_value)
                        did_any = True
                    else:
                        missing.append(f"{field_key} -> '{target_value}' (not in options)")
                else:
                    self.vars[field_key].set(target_value)
                    did_any = True
            else:
                missing.append(f"{field_key} (field not found)")
        return did_any, missing

    def apply_preset_now(self, selector_field_key: str):
        # Apply ONLY the preset belonging to this selector field.
        m = self.preset_maps.get(selector_field_key, {})
        source_name = m.get("source", {}).get("name", "presets")
        presets = self._get_preset_source_dict(source_name)

        preset_key = self._get_selected_preset_key_for_field(selector_field_key)
        preset = presets.get(preset_key, {})

        mode_field = self._find_mode_field_for_selector(selector_field_key)
        mode = self._get_mode_value(mode_field)

        did_any = False
        missing = []

        if ("Apply preset to fields" in mode) or ("Both" in mode):
            did_any, missing = self._apply_preset_to_fields(preset)

        msg = []
        if did_any:
            msg.append(f"Preset '{preset.get('label', preset_key)}' applied to fields (unlocked only).")
        else:
            msg.append("Nothing to apply (or preset is None / everything locked).")

        if missing:
            msg.append("\nThese preset targets were not applied:\n- " + "\n- ".join(missing[:25]))
            if len(missing) > 25:
                msg.append(f"... (+{len(missing)-25} more)")

        messagebox.showinfo("Preset", "\n".join(msg))
        self._schedule_live_preview()

    # ---------------------------
    # Build sections (updated to support source/filter_prefix + multiple preset selectors)
    # ---------------------------
    def _build_sections(self):
        for fr in self.section_frames:
            fr.destroy()
        self.section_frames.clear()
        self.vars.clear()
        self.weight_vars.clear()
        self.lock_vars.clear()
        self.widgets.clear()
        self.multi_widgets.clear()
        self.preset_maps.clear()

        ui_cfg = self._get_ui_cfg()

        sections_order = self.cfg.get("sections_order", [])
        sections = self.cfg.get("sections", {})

        for section_name in sections_order:
            sec = sections.get(section_name, None)
            if not sec or not sec.get("enable", True):
                continue

            frame = ttk.LabelFrame(self.scroll.inner, text=section_name, padding=10)
            frame.pack(fill="x", pady=6)
            self.section_frames.append(frame)

            fields = sec.get("fields", {})
            row = 0
            frame.columnconfigure(1, weight=1)

            for field_key, field in fields.items():
                ftype = field.get("type", "dropdown")
                label = field.get("label", field_key)

                ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)

                if ui_cfg["show_lock_for_each_field"]:
                    self.lock_vars[field_key] = tk.BooleanVar(value=False)
                    self._attach_trace(self.lock_vars[field_key])

                # --- preset selector (NEW)
                if ftype == "preset_selector":
                    preset_labels, default_label = self._build_preset_map_for_field(field_key, field)

                    var = tk.StringVar(value=default_label or (preset_labels[0] if preset_labels else "None"))
                    self.vars[field_key] = var
                    self._attach_trace(var)

                    cb = ttk.Combobox(frame, textvariable=var, values=preset_labels, state="readonly")
                    cb.grid(row=row, column=1, sticky="ew", pady=4)
                    self.widgets[field_key] = cb
                    self.scroll.bind_inner_combobox(cb)  # <-- FIX: combobox wheel guard

                    # per-selector apply button
                    btn = ttk.Button(frame, text="Apply Preset Now", command=lambda k=field_key: self.apply_preset_now(k))
                    btn.grid(row=row, column=2, columnspan=3, sticky="e", padx=(10, 0), pady=4)

                    row += 1
                    continue

                # --- preset mode
                if ftype == "preset_mode":
                    options = field.get("options", ["Add preset tags to prompt"])
                    var = tk.StringVar(value=options[0])
                    self.vars[field_key] = var
                    self._attach_trace(var)

                    cb = ttk.Combobox(frame, textvariable=var, values=options, state="readonly")
                    cb.grid(row=row, column=1, sticky="ew", pady=4)
                    self.widgets[field_key] = cb
                    self.scroll.bind_inner_combobox(cb)  # <-- FIX: combobox wheel guard

                    row += 1
                    continue

                # --- multiselect
                if ftype == "multiselect":
                    options = field.get("options", ["none"])

                    box_frame = ttk.Frame(frame)
                    box_frame.grid(row=row, column=1, sticky="ew", pady=4)
                    box_frame.columnconfigure(0, weight=1)

                    lb = tk.Listbox(
                        box_frame,
                        selectmode="extended",
                        height=ui_cfg["multiselect_height"],
                        exportselection=False
                    )
                    for opt in options:
                        lb.insert("end", opt)
                    lb.grid(row=0, column=0, sticky="ew")

                    sb = ttk.Scrollbar(box_frame, orient="vertical", command=lb.yview)
                    sb.grid(row=0, column=1, sticky="ns")
                    lb.configure(yscrollcommand=sb.set)

                    btn_clear = ttk.Button(box_frame, text="Clear", width=7, command=lambda k=field_key: self.clear_multiselect(k))
                    btn_clear.grid(row=0, column=2, padx=(8, 0), sticky="n")

                    self.multi_widgets[field_key] = lb
                    self._bind_listbox_preview(lb)

                    if ui_cfg["show_weight_for_each_field"]:
                        wvar = tk.DoubleVar(value=ui_cfg["default_weight"])
                        self.weight_vars[field_key] = wvar
                        self._attach_trace(wvar)

                        ttk.Label(frame, text="Weight").grid(row=row, column=2, sticky="e", padx=(10, 6), pady=4)

                        try:
                            spin = ttk.Spinbox(
                                frame,
                                from_=ui_cfg["weight_min"],
                                to=ui_cfg["weight_max"],
                                increment=ui_cfg["weight_step"],
                                textvariable=wvar,
                                width=8
                            )
                        except Exception:
                            spin = tk.Spinbox(
                                frame,
                                from_=ui_cfg["weight_min"],
                                to=ui_cfg["weight_max"],
                                increment=ui_cfg["weight_step"],
                                textvariable=wvar,
                                width=8
                            )
                        spin.grid(row=row, column=3, sticky="e", pady=4)

                    if ui_cfg["show_lock_for_each_field"]:
                        ttk.Checkbutton(frame, text="Lock", variable=self.lock_vars[field_key]).grid(
                            row=row, column=4, sticky="w", padx=(10, 0), pady=4
                        )

                    row += 1
                    continue

                # --- normal dropdown
                options = field.get("options", ["none"])
                default = options[0] if options else "none"
                var = tk.StringVar(value=default)
                self.vars[field_key] = var
                self._attach_trace(var)

                cb = ttk.Combobox(frame, textvariable=var, values=options, state="readonly")
                cb.grid(row=row, column=1, sticky="ew", pady=4)
                self.widgets[field_key] = cb
                self.scroll.bind_inner_combobox(cb)  # <-- FIX: combobox wheel guard

                if ui_cfg["show_weight_for_each_field"]:
                    wvar = tk.DoubleVar(value=ui_cfg["default_weight"])
                    self.weight_vars[field_key] = wvar
                    self._attach_trace(wvar)

                    ttk.Label(frame, text="Weight").grid(row=row, column=2, sticky="e", padx=(10, 6), pady=4)

                    try:
                        spin = ttk.Spinbox(
                            frame,
                            from_=ui_cfg["weight_min"],
                            to=ui_cfg["weight_max"],
                            increment=ui_cfg["weight_step"],
                            textvariable=wvar,
                            width=8
                        )
                    except Exception:
                        spin = tk.Spinbox(
                            frame,
                            from_=ui_cfg["weight_min"],
                            to=ui_cfg["weight_max"],
                            increment=ui_cfg["weight_step"],
                            textvariable=wvar,
                            width=8
                        )
                    spin.grid(row=row, column=3, sticky="e", pady=4)

                if ui_cfg["show_lock_for_each_field"]:
                    ttk.Checkbutton(frame, text="Lock", variable=self.lock_vars[field_key]).grid(
                        row=row, column=4, sticky="w", padx=(10, 0), pady=4
                    )

                row += 1

        if self.live_preview_var.get():
            self._schedule_live_preview()

    # ---------------------------
    # Multi-select helpers
    # ---------------------------
    def clear_multiselect(self, field_key: str):
        lb = self.multi_widgets.get(field_key)
        if lb:
            lb.selection_clear(0, "end")
        self._schedule_live_preview()

    def _get_multiselect_values(self, field_key: str) -> list[str]:
        lb = self.multi_widgets.get(field_key)
        if not lb:
            return []
        sel = lb.curselection()
        vals = [str(lb.get(i)).strip() for i in sel]
        # Remove skip values
        out = []
        for v in vals:
            if not self._is_skip_value(v):
                out.append(v)
        return out

    # ---------------------------
    # Randomize + Locks (skip all negative sections by name)
    # ---------------------------
    def _random_choice(self, options: list[str], allow_none: bool, none_probability: float) -> str:
        if not options:
            return "none"
        if allow_none and random.random() < none_probability:
            return "none"
        non_none = [o for o in options if not self._is_skip_value(o)]
        if non_none:
            return random.choice(non_none)
        return random.choice(list(options))

    def randomize_unlocked(self):
        r_cfg = self._get_random_cfg()
        sections = self.cfg.get("sections", {})
        sections_order = self.cfg.get("sections_order", [])

        for section_name in sections_order:
            # skip negative sections by name
            if "Negative" in section_name:
                continue

            sec = sections.get(section_name)
            if not sec or not sec.get("enable", True):
                continue

            fields = sec.get("fields", {})
            for field_key, field in fields.items():
                ftype = field.get("type", "dropdown")
                if ftype in ("preset_selector", "preset_mode"):
                    continue

                if r_cfg["respect_locks"] and self.lock_vars.get(field_key, tk.BooleanVar(value=False)).get():
                    continue

                options = field.get("options", ["none"])

                if ftype == "multiselect":
                    lb = self.multi_widgets.get(field_key)
                    if not lb:
                        continue
                    lb.selection_clear(0, "end")

                    is_quality = (field_key == "quality")
                    mn = r_cfg["quality_min"] if is_quality else r_cfg["multiselect_min"]
                    mx = r_cfg["quality_max"] if is_quality else r_cfg["multiselect_max"]
                    mx = max(mn, mx)

                    candidates = [o for o in options if not self._is_skip_value(o)]
                    if not candidates:
                        continue

                    k = random.randint(mn, min(mx, len(candidates)))
                    picks = random.sample(candidates, k)

                    for i in range(lb.size()):
                        if str(lb.get(i)) in picks:
                            lb.selection_set(i)
                else:
                    if field_key in self.vars:
                        self.vars[field_key].set(self._random_choice(
                            options,
                            allow_none=r_cfg["allow_none"],
                            none_probability=r_cfg["none_probability"]
                        ))

        self.generate_prompt()

    # ---------------------------
    # Prompt generation (UPDATED for positive/outfit/negative presets + helpers)
    # ---------------------------
    def _preset_tags(self, selector_key: str) -> tuple[list[str], dict]:
        """Return (add_tags, preset_dict) for a given preset selector variable."""
        preset_key = self._get_selected_preset_key_for_field(selector_key)
        m = self.preset_maps.get(selector_key, {})
        source_name = m.get("source", {}).get("name", "presets")
        presets = self._get_preset_source_dict(source_name)
        preset = presets.get(preset_key, {})
        add_tags = preset.get("add_tags", [])
        if not isinstance(add_tags, list):
            add_tags = []
        add_tags = [str(x).strip() for x in add_tags if str(x).strip()]
        return add_tags, preset

    def _mode_for_selector(self, selector_key: str) -> str:
        mode_field = self._find_mode_field_for_selector(selector_key)
        return self._get_mode_value(mode_field)

    def generate_prompt(self):
        ui_cfg = self._get_ui_cfg()
        joiner = ui_cfg["prompt_joiner"]

        parts: list[str] = []
        neg_parts: list[str] = []

        # 1) Positive preset (if present)
        if "positive_preset" in self.vars:
            mode = self._mode_for_selector("positive_preset")
            add_tags, _preset = self._preset_tags("positive_preset")
            if ("Add preset tags to prompt" in mode) or ("Both" in mode):
                parts.extend(add_tags)

        # 2) Outfit preset (if present)
        if "outfit_preset" in self.vars:
            mode = self._mode_for_selector("outfit_preset")
            add_tags, _preset = self._preset_tags("outfit_preset")
            if ("Add preset tags to prompt" in mode) or ("Both" in mode):
                parts.extend(add_tags)

        # 3) Negative preset (if present) => goes to NEGATIVE
        if "negative_preset" in self.vars:
            mode = self._mode_for_selector("negative_preset")
            add_tags, _preset = self._preset_tags("negative_preset")
            if ("Add preset tags to prompt" in mode) or ("Both" in mode):
                neg_parts.extend(add_tags)

        # 4) Normal fields by section
        sections_order = self.cfg.get("sections_order", [])
        sections = self.cfg.get("sections", {})

        for section_name in sections_order:
            sec = sections.get(section_name)
            if not sec or not sec.get("enable", True):
                continue

            fields = sec.get("fields", {})
            for field_key, field in fields.items():
                ftype = field.get("type", "dropdown")

                # preset selectors/modes are handled above
                if ftype in ("preset_selector", "preset_mode"):
                    continue

                # Special: Negative Prompt Helpers section / neg_helpers field
                if "Negative" in section_name or field_key.lower().startswith("neg"):
                    if ftype == "multiselect":
                        vals = self._get_multiselect_values(field_key)
                        neg_parts.extend(vals)
                    else:
                        val = self.vars.get(field_key).get().strip() if field_key in self.vars else ""
                        if not self._is_skip_value(val):
                            # This is often a long comma-separated string, keep as-is
                            neg_parts.append(val)
                    continue

                # weighting
                w = 1.0
                if field_key in self.weight_vars:
                    try:
                        w = float(self.weight_vars[field_key].get())
                    except Exception:
                        w = 1.0

                if ftype == "multiselect":
                    vals = self._get_multiselect_values(field_key)
                    for v in vals:
                        parts.append(self.apply_weight(v, w))
                else:
                    val = self.vars.get(field_key).get().strip() if field_key in self.vars else ""
                    if self._is_skip_value(val):
                        continue
                    parts.append(self.apply_weight(val, w))

        # Final join + clean
        positive = joiner.join([p for p in parts if str(p).strip()])
        negative = joiner.join([p for p in neg_parts if str(p).strip()])

        self.pos_text.delete("1.0", "end")
        self.pos_text.insert("end", positive)

        self.neg_text.delete("1.0", "end")
        self.neg_text.insert("end", negative)

    # ---------------------------
    # Copy buttons
    # ---------------------------
    def _clipboard_set(self, txt: str):
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.root.update()

    def copy_positive(self):
        txt = self.pos_text.get("1.0", "end").strip()
        if not txt:
            messagebox.showinfo("Copy", "Nothing to copy. Generate a prompt first.")
            return
        self._clipboard_set(txt)
        messagebox.showinfo("Copy", "Positive prompt copied!")

    def copy_negative(self):
        txt = self.neg_text.get("1.0", "end").strip()
        if not txt:
            messagebox.showinfo("Copy", "Negative is empty (nothing to copy).")
            return
        self._clipboard_set(txt)
        messagebox.showinfo("Copy", "Negative prompt copied!")

    def copy_both(self):
        pos = self.pos_text.get("1.0", "end").strip()
        neg = self.neg_text.get("1.0", "end").strip()

        if not pos and not neg:
            messagebox.showinfo("Copy", "Nothing to copy. Generate a prompt first.")
            return

        if neg:
            txt = f"{pos}\n\nNEGATIVE:\n{neg}" if pos else f"NEGATIVE:\n{neg}"
        else:
            txt = pos

        self._clipboard_set(txt)
        messagebox.showinfo("Copy", "Both copied!")

    # ---------------------------
    # Clear selections
    # ---------------------------
    def clear_selections(self):
        ui_cfg = self._get_ui_cfg()

        sections = self.cfg.get("sections", {})
        for sec_name, sec in sections.items():
            if not sec.get("enable", True):
                continue
            fields = sec.get("fields", {})
            for field_key, field in fields.items():
                ftype = field.get("type", "dropdown")

                if ftype == "preset_selector":
                    # reset to default label (none/neg_none/first)
                    preset_labels, default_label = self._build_preset_map_for_field(field_key, field)
                    if field_key in self.vars:
                        self.vars[field_key].set(default_label or (preset_labels[0] if preset_labels else "None"))
                    continue

                if ftype == "preset_mode":
                    options = field.get("options", [])
                    if options and field_key in self.vars:
                        self.vars[field_key].set(options[0])
                    continue

                if ftype == "multiselect":
                    self.clear_multiselect(field_key)
                else:
                    options = field.get("options", ["none"])
                    if field_key in self.vars and options:
                        self.vars[field_key].set(options[0])

                if field_key in self.weight_vars:
                    self.weight_vars[field_key].set(ui_cfg["default_weight"])

        self.pos_text.delete("1.0", "end")
        self.neg_text.delete("1.0", "end")
        self._schedule_live_preview()

    # ---------------------------
    # JSON / reload
    # ---------------------------
    def reload_json(self):
        try:
            self.cfg = load_config(self.config_path)
            self._build_sections()
            self.pos_text.delete("1.0", "end")
            self.neg_text.delete("1.0", "end")
            messagebox.showinfo("Reload", "Reloaded JSON and rebuilt GUI.")
            self._schedule_live_preview()
        except Exception as e:
            messagebox.showerror("Reload failed", str(e))

    def open_json_file_dialog(self):
        path = filedialog.askopenfilename(
            title="Select config JSON",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            self.cfg = load_config(path)
            self.config_path = path
            self._build_sections()
            self.pos_text.delete("1.0", "end")
            self.neg_text.delete("1.0", "end")
            messagebox.showinfo("Loaded", f"Loaded config:\n{path}")
            self._schedule_live_preview()
        except Exception as e:
            messagebox.showerror("Load failed", str(e))

    def apply_filter(self):
        query = self.search_var.get().strip().lower()
        if not query:
            return

        filtered = json.loads(json.dumps(self.cfg))
        sections_order = filtered.get("sections_order", [])
        sections = filtered.get("sections", {})

        for section_name in sections_order:
            sec = sections.get(section_name, None)
            if not sec or not sec.get("enable", True):
                continue
            new_fields = {}
            for field_key, field in sec.get("fields", {}).items():
                label = str(field.get("label", field_key)).lower()
                if query in label or query in field_key.lower():
                    new_fields[field_key] = field
            sec["fields"] = new_fields

        self.cfg = filtered
        self._build_sections()

    def clear_filter(self):
        self.search_var.set("")
        self.cfg = load_config(self.config_path)
        self._build_sections()


def main():
    root = tk.Tk()
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), CONFIG_FILE)
    ensure_config_exists(config_path)

    app = OutfitPromptApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()