"""One semantic terminal palette. Actual font/zoom belongs to the host terminal."""
from prompt_toolkit.styles import Style

COLORS = {
    '': '#e7eef5 bg:#101923',
    'title': '#f6fbff bg:#172737 bold',
    'nav': '#b6c9d9 bg:#172737',
    'active': '#10242a bg:#8be4cf bold',
    'accent': '#8be4cf bold',
    'muted': '#a8bccd',
    'selected': '#ffffff bg:#304d61 bold',
    'warn': '#ffcf89 bold',
    'error': '#ffb4ae bold',
    'input': '#ffffff bg:#304d61',
    'section': '#c4d6e5 bold',
    'primary': '#10242a bg:#8be4cf bold',
    'success': '#a5e9c2 bold',
    'border': '#7894a8',
    'plot': '#c0eee2',
    'panel': '#c8d7e4 bg:#172737',
    'paneltitle': '#8be4cf bg:#172737 bold',
    'panelplot': '#c0eee2 bg:#172737',
}

def terminal_style():
    return Style.from_dict(COLORS)
