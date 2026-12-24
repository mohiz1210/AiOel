"""Render the Control Tower's recorded movements in a browser-local player."""

import json
from pathlib import Path

import streamlit as st

from team import STAMP
from ui.map_palette import COURIER_COLOR, RIVAL_COLOR


VEHICLE_PALETTE = [COURIER_COLOR, '#0b7285', '#2b8a3e', '#5f3dc4', '#1864ab', '#087f5b', '#364fc7', '#2f9e44']
RIVAL_PALETTE = [RIVAL_COLOR, '#d9480f', '#9c36b5', '#e67700', '#c92a2a']


def _combine_slot_trips(trips):
    by_vehicle = {}
    for trip in trips:
        by_vehicle.setdefault(trip['Vehicle'], []).append(trip)
    vehicles = sorted(by_vehicle)
    vehicle_tracks = []
    rival_source = []
    for v in vehicles:
        track = [frame[0] for t in by_vehicle[v] for frame in t['Replay']]
        vehicle_tracks.append(track)
        rival_track = [frame[1:] for t in by_vehicle[v] for frame in t['Replay']]
        if len(rival_track) > len(rival_source):
            rival_source = rival_track
    max_len = max((len(t) for t in vehicle_tracks), default=0)
    num_rivals = len(rival_source[0]) if rival_source else 1
    frames = []
    for step in range(max_len):
        v_positions = [track[min(step, len(track) - 1)] for track in vehicle_tracks]
        r_positions = list(rival_source[min(step, len(rival_source) - 1)]) if rival_source else [None] * num_rivals
        frames.append(tuple(v_positions + r_positions))
    return vehicles, num_rivals, frames


def show_map(city, *, trip=None, destination=None, trips=None, destinations=None, message=''):
    if trips:
        vehicles, num_rivals, frames = _combine_slot_trips(trips)
        num_vehicles = len(vehicles)
        colors = ([VEHICLE_PALETTE[i % len(VEHICLE_PALETTE)] for i in range(num_vehicles)]
                  + [RIVAL_PALETTE[i % len(RIVAL_PALETTE)] for i in range(num_rivals)])
        actor_labels = ([f'V{v}' for v in vehicles]
                        + ([f'R{i + 1}' for i in range(num_rivals)] if num_rivals > 1 else ['R']))
        actor_names = ([f'Vehicle {v}' for v in vehicles]
                       + ([f'Rival {i + 1}' for i in range(num_rivals)] if num_rivals > 1 else ['Rival']))
        outcome = f'{num_vehicles} vehicles active'
        dest = destinations[0] if destinations else None
    else:
        frames = trip['Replay'] if trip else ()
        num_vehicles = 1
        num_rivals = max(1, (len(frames[0]) - 1) if frames else 1)
        colors = [COURIER_COLOR] + [RIVAL_PALETTE[i % len(RIVAL_PALETTE)] for i in range(num_rivals)]
        v_num = trip['Vehicle'] if trip else 1
        actor_labels = ['V'] + ([f'R{i + 1}' for i in range(num_rivals)] if num_rivals > 1 else ['R'])
        actor_names = [f'Vehicle {v_num}'] + ([f'Rival {i + 1}' for i in range(num_rivals)] if num_rivals > 1 else ['Rival'])
        outcome = trip['Status'] if trip else ''
        dest = destination
    payload = {
        'grid': city.grid.tolist(),
        'depot': city.start,
        'destination': dest,
        'frames': frames,
        'vehicle': trip['Vehicle'] if trip else None,
        'numVehicles': num_vehicles,
        'actorLabels': actor_labels,
        'actorNames': actor_names,
        'outcome': outcome,
        'message': message,
        'stamp': STAMP,
        'colors': colors,
    }
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    page = template.replace('__MAP_DATA__', json.dumps(payload).replace('<', '\\u003c'))
    scene = Path(__file__).with_name('city_scene.js').read_text(encoding='utf-8')
    st.iframe(page.replace('__CITY_SCENE__', scene), alt='Control Tower 3D city replay', tab_index=0)
