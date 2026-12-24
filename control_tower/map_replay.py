"""Render the Control Tower's recorded movements in a browser-local player."""

import json
from pathlib import Path

import streamlit as st

from team import STAMP
from ui.map_palette import COURIER_COLOR, RIVAL_COLOR


def show_map(city, *, trip=None, destination=None, message=''):
    payload = {
        'grid': city.grid.tolist(),
        'depot': city.start,
        'destination': destination,
        'frames': trip['Replay'] if trip else (),
        'vehicle': trip['Vehicle'] if trip else None,
        'outcome': trip['Status'] if trip else '',
        'message': message,
        'stamp': STAMP,
        'colors': [COURIER_COLOR, RIVAL_COLOR],
    }
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    page = template.replace('__MAP_DATA__', json.dumps(payload).replace('<', '\\u003c'))
    st.iframe(page, alt='Control Tower city map and movement controls', tab_index=0)
