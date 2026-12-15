"""AppleScript, run in-process through NSAppleScript (much faster than spawning `osascript`)."""

from Foundation import NSAppleScript


def compile_script(source: str) -> NSAppleScript:
    """Compile once, run many times with `executeAndReturnError_`."""
    script = NSAppleScript.alloc().initWithSource_(source)
    ok, err = script.compileAndReturnError_(None)
    if not ok:
        raise RuntimeError(f"AppleScript failed to compile: {err}")
    return script
