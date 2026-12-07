# Legacy Sunday files

These modules are retained for reference and are not used by the current
`python gui.py` application:

- `assistant.py`: superseded single-provider assistant implementation.
- `ayu.py`: standalone system-voice enumeration experiment.
- `gui_speak.py` and `gui_text.py`: older separate-mode Tk interfaces.
- `main.py`: older process supervisor for those interfaces.
- `sunday_gui.py`: older full-screen Tk dashboard.

The supported desktop entry point is `gui.py`; it launches the compatibility
wrapper `assistant1.py`, which imports the runtime from `sunday/core/`.
