"""Tk UI smoke test using only the simulated desktop and a declined dialog."""

from unittest.mock import patch

from windows_ui import Window, messagebox

window = Window()
passed = False


def verify():
    global passed
    if window.job:
        window.after(100, verify)
        return
    assert window.state_text.get() == "Done", window.log.get("1.0", "end")
    assert window.companion.state[0] == "done"
    assert window.companion.window.winfo_ismapped()
    window.show_character.set(False)
    assert not window.companion.window.winfo_ismapped()
    window.provider.current(1)
    window.mode.current(3)
    window.refresh()
    window.entry.insert(0, "Enter a name")
    with patch.object(messagebox, "askyesno", return_value=False) as consent:
        window.go.invoke()
        consent.assert_called_once()
        assert consent.call_args.kwargs["default"] == "no"
        assert window.job is None
    passed = True
    window.destroy()


window.after(100, window.go.invoke)
window.after(300, verify)
window.after(16000, window.destroy)
window.mainloop()
assert passed
print("Tk demo and consent cancellation passed")
