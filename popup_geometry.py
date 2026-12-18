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
