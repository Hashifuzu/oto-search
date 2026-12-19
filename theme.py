"""Match the native title bars to the dark interface."""

def dark_caption(form):
    # Older Windows builds can ignore the optional caption and text colors.
    try:
        from webview.platforms.winforms import DwmSetWindowAttribute
        hwnd=form.Handle.ToInt32()
        DwmSetWindowAttribute(hwnd,20,1)
        DwmSetWindowAttribute(hwnd,35,0x0C0C0C)
        DwmSetWindowAttribute(hwnd,36,0xF6F6F6)
    except (ImportError,AttributeError,OSError):
        pass
