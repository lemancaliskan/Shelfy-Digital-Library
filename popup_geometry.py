"""Screen-aware placement for anchored action menus (logical pixels)."""


def menu_position(anchor, menu_size, available, margin=8, gap=4):
    """Return a top-left point, preferring below, then above the anchor.

    Rectangles are (x, y, width, height); their right/bottom edges are exclusive.
    The available rectangle excludes the operating system's reserved screen area.
    """
    ax, ay, aw, ah = anchor
    mw, mh = menu_size
    sx, sy, sw, sh = available
    mx = min(margin, max(0, (sw - mw) // 2))
    my = min(margin, max(0, (sh - mh) // 2))
    left, top = sx + mx, sy + my
    right, bottom = sx + sw - mx, sy + sh - my
    below = ay + ah + gap
    above = ay - gap - mh
    if below + mh <= bottom:
        y = below
    elif above >= top:
        y = above
    else:
        # Neither side fits: favor the larger side and keep the menu on screen.
        y = below if bottom - below >= ay - gap - top else above
    x = ax + aw - mw
    return (max(left, min(x, right - mw)), max(top, min(y, bottom - mh)))


def preferred_dialog_size(preferred, available, margins=(40, 60)):
    """Clamp an initial client size in logical pixels, leaving room for chrome.

    The layout's own minimum size is still authoritative; scrollable forms
    remain usable when their preferred size does not fit.
    """
    return tuple(max(1, min(int(wanted), int(space) - int(margin)))
                 for wanted, space, margin in zip(preferred, available, margins))


def fit_window_rect(frame, available, minimum=(1, 1)):
    """Fit a normal window to one screen, respecting its layout minimum.

    For a minimum larger than the screen, keep the top/left reachable instead
    of moving the title bar out of view. All coordinates are logical pixels.
    """
    x, y, w, h = frame
    sx, sy, sw, sh = available
    w = max(1, minimum[0], min(w, sw))
    h = max(1, minimum[1], min(h, sh))
    return (max(sx, min(x, sx + sw - w)),
            max(sy, min(y, sy + sh - h)), w, h)
