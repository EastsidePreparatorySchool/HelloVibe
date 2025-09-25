import os
import random
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import tkinter as tk
from tkinter import ttk, messagebox

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - handled at runtime
    OpenAI = None  # type: ignore


APP_TITLE = "Hello Vibe Story Mixer"
BACKGROUND_COLOR = "#F7E7FF"
ACCENT_COLOR = "#6B4EFF"
TEXT_COLOR = "#2D143F"
CARD_COLOR = "#FFFFFF"
BORDER_COLOR = "#D2B7FF"


class SceneGeneratorApp(tk.Tk):
    """Interactive desktop experience for mixing character-driven scenes."""

    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.configure(bg=BACKGROUND_COLOR)
        self.geometry("960x720")
        self.resizable(True, True)

        self.character_dir = Path("characters")
        self.character_dir.mkdir(parents=True, exist_ok=True)
        self.scenes_dir = Path("scenes")
        self.scenes_dir.mkdir(parents=True, exist_ok=True)

        self._client = None
        self._character_vars: Dict[str, tk.BooleanVar] = {}
        self._character_text: Dict[str, str] = {}
        self._loading_thread: threading.Thread | None = None

        self._build_ui()
        self._load_characters()

    # ------------------------------------------------------------------
    # UI SETUP
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=BACKGROUND_COLOR)
        header.pack(fill=tk.X, padx=30, pady=(24, 16))

        title = tk.Label(
            header,
            text="✨ Scene Playground",
            font=("Fredoka One", 28),
            fg=ACCENT_COLOR,
            bg=BACKGROUND_COLOR,
        )
        title.pack(anchor=tk.W)

        subtitle = tk.Label(
            header,
            text="Assemble your cast, craft the vibe, and watch the dialogue bloom!",
            font=("Poppins", 14),
            fg=TEXT_COLOR,
            bg=BACKGROUND_COLOR,
        )
        subtitle.pack(anchor=tk.W, pady=(4, 0))

        content = tk.Frame(self, bg=BACKGROUND_COLOR)
        content.pack(fill=tk.BOTH, expand=True, padx=24, pady=12)
        content.columnconfigure(0, weight=1)
        content.columnconfigure(1, weight=2)

        self._build_cast_column(content)
        self._build_story_column(content)

    def _build_cast_column(self, parent: tk.Frame) -> None:
        cast_card = tk.LabelFrame(
            parent,
            text="Choose Your Cast",
            font=("Poppins", 14, "bold"),
            fg=ACCENT_COLOR,
            bg=CARD_COLOR,
            labelanchor="n",
            bd=3,
            relief=tk.GROOVE,
        )
        cast_card.configure(highlightbackground=BORDER_COLOR, highlightcolor=BORDER_COLOR)
        cast_card.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        cast_card.rowconfigure(0, weight=1)
        cast_card.columnconfigure(0, weight=1)

        canvas = tk.Canvas(cast_card, bg=CARD_COLOR, highlightthickness=0)
        canvas.grid(row=0, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(cast_card, orient="vertical", command=canvas.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")

        canvas.configure(yscrollcommand=scrollbar.set)

        self._checkbox_container = tk.Frame(canvas, bg=CARD_COLOR)
        canvas.create_window((0, 0), window=self._checkbox_container, anchor="nw")

        self._checkbox_container.bind(
            "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        empty_msg = tk.Label(
            cast_card,
            text="Drop .md character files into the characters folder\nThey'll appear here automatically!",
            font=("Poppins", 11),
            fg=TEXT_COLOR,
            bg=CARD_COLOR,
            justify=tk.CENTER,
        )
        empty_msg.grid(row=1, column=0, columnspan=2, pady=12)
        self._empty_msg = empty_msg

    def _build_story_column(self, parent: tk.Frame) -> None:
        story_card = tk.Frame(parent, bg=CARD_COLOR, bd=3, relief=tk.GROOVE)
        story_card.configure(highlightbackground=BORDER_COLOR, highlightcolor=BORDER_COLOR)
        story_card.grid(row=0, column=1, sticky="nsew")
        story_card.columnconfigure(0, weight=1)

        form = tk.Frame(story_card, bg=CARD_COLOR)
        form.grid(row=0, column=0, sticky="ew", padx=18, pady=18)
        form.columnconfigure(1, weight=1)

        self._add_label(form, "Scene Setting", row=0)
        self.scene_entry = self._add_entry(form, "Where does the magic happen?", row=0)

        self._add_label(form, "Conflict Spark", row=1)
        self.conflict_entry = self._add_entry(form, "What shakes things up?", row=1)

        self._add_label(form, "Dialog Turns", row=2)
        self.turns_spinbox = ttk.Spinbox(
            form,
            from_=2,
            to=30,
            increment=1,
            width=10,
            font=("Poppins", 12),
        )
        self.turns_spinbox.grid(row=2, column=1, sticky="w", pady=6)
        self.turns_spinbox.set("8")

        self._add_label(form, "OpenAI API Key", row=3)
        self.api_key_entry = self._add_entry(form, "Leave blank to use OPENAI_API_KEY", row=3, show="•")

        self.generate_button = tk.Button(
            story_card,
            text="🎬 Roll Scene!",
            font=("Poppins", 16, "bold"),
            bg=ACCENT_COLOR,
            fg="white",
            activebackground="#8E6CFF",
            activeforeground="white",
            relief=tk.RAISED,
            padx=18,
            pady=8,
            command=self._start_generation,
        )
        self.generate_button.grid(row=1, column=0, pady=(0, 10))

        self.status_label = tk.Label(
            story_card,
            text="Pick your cast and set the scene!",
            font=("Poppins", 12),
            fg=TEXT_COLOR,
            bg=CARD_COLOR,
        )
        self.status_label.grid(row=2, column=0, pady=(0, 12))

        output_frame = tk.LabelFrame(
            story_card,
            text="Scene Preview",
            font=("Poppins", 13, "bold"),
            fg=ACCENT_COLOR,
            bg=CARD_COLOR,
            labelanchor="n",
        )
        output_frame.grid(row=3, column=0, sticky="nsew", padx=18, pady=(0, 18))
        output_frame.rowconfigure(0, weight=1)
        output_frame.columnconfigure(0, weight=1)

        self.output_text = tk.Text(
            output_frame,
            font=("Nunito", 12),
            wrap=tk.WORD,
            bg="#FBF7FF",
            fg=TEXT_COLOR,
            relief=tk.FLAT,
        )
        self.output_text.grid(row=0, column=0, sticky="nsew")

        output_scroll = ttk.Scrollbar(output_frame, orient="vertical", command=self.output_text.yview)
        output_scroll.grid(row=0, column=1, sticky="ns")
        self.output_text.configure(yscrollcommand=output_scroll.set)

    def _add_label(self, parent: tk.Frame, text: str, row: int) -> None:
        label = tk.Label(
            parent,
            text=text,
            font=("Poppins", 12, "bold"),
            fg=TEXT_COLOR,
            bg=CARD_COLOR,
        )
        label.grid(row=row, column=0, sticky="w", pady=6, padx=(0, 12))

    def _add_entry(
        self,
        parent: tk.Frame,
        placeholder: str,
        row: int,
        show: str | None = None,
    ) -> tk.Entry:
        entry = tk.Entry(
            parent,
            font=("Poppins", 12),
            fg=TEXT_COLOR,
            bg="#F5EDFF",
            relief=tk.FLAT,
            show=show if show else None,
        )
        entry.grid(row=row, column=1, sticky="ew", pady=6)
        entry.insert(0, "")
        entry.placeholder = placeholder  # type: ignore[attr-defined]
        entry.bind("<FocusIn>", self._clear_placeholder)
        entry.bind("<FocusOut>", self._restore_placeholder)
        entry_placeholder_map[id(entry)] = placeholder
        self.after(50, lambda: self._restore_placeholder_for(entry))
        return entry

    # ------------------------------------------------------------------
    # PLACEHOLDER HANDLERS
    # ------------------------------------------------------------------
    def _clear_placeholder(self, event: tk.Event) -> None:  # type: ignore[override]
        widget = event.widget
        placeholder = entry_placeholder_map.get(id(widget))
        if placeholder and widget.get() == placeholder:
            widget.delete(0, tk.END)
            widget.configure(fg=TEXT_COLOR, show="" if widget is not self.api_key_entry else "•")

    def _restore_placeholder(self, event: tk.Event) -> None:  # type: ignore[override]
        self._restore_placeholder_for(event.widget)

    def _restore_placeholder_for(self, widget: tk.Entry) -> None:
        placeholder = entry_placeholder_map.get(id(widget))
        if placeholder and not widget.get():
            widget.insert(0, placeholder)
            widget.configure(fg="#8C7DA1", show="")

    # ------------------------------------------------------------------
    # CHARACTER LOADING
    # ------------------------------------------------------------------
    def _load_characters(self) -> None:
        for child in self._checkbox_container.winfo_children():
            child.destroy()
        self._character_vars.clear()
        self._character_text.clear()

        character_files = sorted(self.character_dir.glob("*.md"))
        if not character_files:
            self._empty_msg.configure(state=tk.NORMAL)
            return

        self._empty_msg.configure(state=tk.HIDDEN)

        for idx, path in enumerate(character_files):
            name = path.stem.replace("_", " ").title()
            backstory = path.read_text(encoding="utf-8", errors="ignore")
            self._character_text[name] = backstory

            var = tk.BooleanVar(value=False)
            self._character_vars[name] = var

            frame = tk.Frame(self._checkbox_container, bg=CARD_COLOR, bd=1, relief=tk.FLAT)
            frame.grid(row=idx, column=0, sticky="ew", padx=6, pady=4)
            frame.columnconfigure(1, weight=1)

            check = tk.Checkbutton(
                frame,
                variable=var,
                onvalue=True,
                offvalue=False,
                bg=CARD_COLOR,
                activebackground=CARD_COLOR,
            )
            check.grid(row=0, column=0, padx=(4, 12))

            name_label = tk.Label(
                frame,
                text=name,
                font=("Poppins", 12, "bold"),
                fg=TEXT_COLOR,
                bg=CARD_COLOR,
            )
            name_label.grid(row=0, column=1, sticky="w")

    # ------------------------------------------------------------------
    # GENERATION FLOW
    # ------------------------------------------------------------------
    def _start_generation(self) -> None:
        if self._loading_thread and self._loading_thread.is_alive():
            return

        selected = [name for name, var in self._character_vars.items() if var.get()]
        if len(selected) < 2:
            messagebox.showwarning("Need more characters", "Pick at least two cast members to riff off each other!")
            return

        scene_setting = self.scene_entry.get().strip()
        conflict = self.conflict_entry.get().strip()
        turns_value = self.turns_spinbox.get().strip()

        if not scene_setting:
            messagebox.showwarning("Missing scene", "Give your scene a backdrop so everyone knows the vibe.")
            return
        if not conflict:
            messagebox.showwarning("Missing spark", "What's the twist? Add a conflict spark to guide the drama.")
            return
        try:
            turns = int(turns_value)
        except ValueError:
            messagebox.showwarning("Turns needed", "Dialog turns must be a number between 2 and 30.")
            return
        if turns < 2 or turns > 30:
            messagebox.showwarning("Turns out of range", "Dialog turns must be between 2 and 30.")
            return

        api_key = self.api_key_entry.get().strip()
        if not api_key or api_key == entry_placeholder_map.get(id(self.api_key_entry)):
            api_key = os.getenv("OPENAI_API_KEY", "")
        if not api_key:
            messagebox.showerror("API key missing", "Add an OpenAI API key to keep the improv flowing.")
            return

        self.generate_button.configure(state=tk.DISABLED)
        self.status_label.configure(text="🎨 Crafting scene outline...")
        self.output_text.delete("1.0", tk.END)

        self._loading_thread = threading.Thread(
            target=self._generate_scene,
            args=(selected, scene_setting, conflict, turns, api_key),
            daemon=True,
        )
        self._loading_thread.start()

    def _generate_scene(
        self,
        selected: List[str],
        scene_setting: str,
        conflict: str,
        turns: int,
        api_key: str,
    ) -> None:
        try:
            client = self._get_openai_client(api_key)
            dialog_lines: List[str] = []
            history: List[Tuple[str, str]] = []

            for turn in range(1, turns + 1):
                speaker = random.choice(selected)
                prompt = self._build_prompt(
                    selected,
                    scene_setting,
                    conflict,
                    history,
                    speaker,
                    turn,
                )
                self._update_status(f"🎭 Turn {turn}/{turns}: {speaker} stepping up...")
                response_text = self._call_openai(client, prompt)
                history.append((speaker, response_text))
                dialog_line = f"{speaker}: {response_text.strip()}"
                dialog_lines.append(dialog_line)
                self._append_output(dialog_line + "\n\n")

            file_path = self._write_scene_file(
                scene_setting,
                conflict,
                selected,
                dialog_lines,
            )
            self._update_status(f"✅ Scene saved to {file_path.name}")
        except Exception as exc:  # noqa: BLE001
            self._update_status("⚠️ Something went sideways. Check details and try again.")
            self._append_output(f"Error: {exc}\n")
        finally:
            self._reset_button()

    def _get_openai_client(self, api_key: str):
        if OpenAI is None:
            raise RuntimeError("The openai package is not installed. Run `pip install openai`." )
        if self._client is None:
            os.environ.setdefault("OPENAI_API_KEY", api_key)
            self._client = OpenAI(api_key=api_key)
        return self._client

    def _build_prompt(
        self,
        characters: List[str],
        scene_setting: str,
        conflict: str,
        history: List[Tuple[str, str]],
        speaker: str,
        turn: int,
    ) -> List[Dict[str, str]]:
        cast_notes = []
        for name in characters:
            backstory = self._character_text.get(name, "")
            cast_notes.append(f"## {name}\n{backstory.strip()}" if backstory.strip() else f"## {name}\nNo backstory provided yet.")
        previous_dialog = "\n".join(f"{spk}: {line}" for spk, line in history)

        system_message = {
            "role": "system",
            "content": (
                "You are a playful improv writer. Keep responses under 80 words, in character, and advance the conflict. "
                "Do not write stage directions beyond quick emotional cues."
            ),
        }

        user_message = {
            "role": "user",
            "content": (
                "# Scene Brief\n"
                f"Setting: {scene_setting}\n"
                f"Conflict: {conflict}\n"
                f"Turn: {turn}\n"
                f"Current Speaker: {speaker}\n\n"
                "# Cast Bios\n"
                + "\n\n".join(cast_notes)
                + "\n\n# Conversation So Far\n"
                + (previous_dialog if previous_dialog else "(No dialogue yet)")
                + "\n\nReply only with the next line of dialogue for the current speaker."
            ),
        }
        return [system_message, user_message]

    def _call_openai(self, client, prompt: List[Dict[str, str]]) -> str:
        response = client.responses.create(
            model="gpt-4o-mini",
            input=prompt,
        )
        return response.output_text.strip()

    def _write_scene_file(
        self,
        scene_setting: str,
        conflict: str,
        selected: List[str],
        dialog_lines: List[str],
    ) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = self.scenes_dir / f"scene_{timestamp}.md"
        header = [
            f"# Scene: {scene_setting}",
            f"**Conflict:** {conflict}",
            f"**Cast:** {', '.join(selected)}",
            "",
            "---",
            "",
        ]
        file_path.write_text("\n".join(header + dialog_lines), encoding="utf-8")
        return file_path

    # ------------------------------------------------------------------
    # UI HELPERS
    # ------------------------------------------------------------------
    def _update_status(self, message: str) -> None:
        self.after(0, lambda: self.status_label.configure(text=message))

    def _append_output(self, text: str) -> None:
        def inner() -> None:
            self.output_text.insert(tk.END, text)
            self.output_text.see(tk.END)

        self.after(0, inner)

    def _reset_button(self) -> None:
        self.after(0, lambda: self.generate_button.configure(state=tk.NORMAL))


def launch() -> None:
    """Launch the Scene Generator application."""

    app = SceneGeneratorApp()
    app.mainloop()


entry_placeholder_map: Dict[int, str] = {}


__all__ = ["launch", "SceneGeneratorApp"]
