"""Pure sRGB contrast helpers for deterministic theme validation."""


def relative_luminance(color):
    value = color.removeprefix('#')
    if len(value) != 6:
        raise ValueError('Expected a six-digit RGB color')
    channels = [int(value[i:i+2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
    return sum(c * weight for c, weight in zip(linear, (.2126, .7152, .0722)))


def contrast_ratio(first, second):
    bright, dark = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (bright + .05) / (dark + .05)


def selection_foreground(background):
    """Use the higher-contrast of white and near-black on the existing accent."""
    return max(('#FFFFFF', '#17151B'), key=lambda color: contrast_ratio(background, color))
