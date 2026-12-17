# Macros

Buttons that each do one thing on the Mac. What they do is in [`host/sidebox_host/providers/macro.py`](../../host/sidebox_host/providers/macro.py).

- **Microphone:** mutes the Mac's default input device. The button follows changes made on the Mac.
- **Keep awake:** while it's on, the Mac doesn't go to sleep or turn off its screen by itself. Closing the lid still puts it to sleep. It turns off when the helper restarts.
- **Screenshot:** opens the screenshot toolbar, like Cmd-Shift-5.
- **Lock:** locks the screen. It isn't in the default layout: drag it onto the screen in the Mac app, or put it in [the layout file](../protocol.md#layout) by hand.
