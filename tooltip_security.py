"""Keep user-supplied tooltip text literal in Qt's auto-rich-text renderer."""
from html import escape


def safe_tooltip(value):
    text = '' if value is None else str(value)
    if any(c in text for c in '<>&\n\r'):
        return '<span>' + escape(text, quote=True).replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br/>') + '</span>'
    return text
