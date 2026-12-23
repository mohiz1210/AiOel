"""Official-instance Streamlit playground for the CS-370 OEL."""
import csv
import os
import html
import secrets
from types import SimpleNamespace
import json
import numpy as np
import plotly.graph_objects as go
import streamlit as st
from engine import ALGORITHMS, ROOT, TERRAINS, City, replay, search

from rival import play_game
from oel_dispatcher import propose_route, run_proposal

from ui.three_scene import show_delivery_scene
from ui.route_graph import show_route_graph
from ui.map_palette import COURIER_COLOR, RIVAL_COLOR, TERRAIN_COLORS
from team import MEMBERS, STAMP



st.set_page_config(page_title="Autonomous Delivery Agent", layout="wide", initial_sidebar_state="collapsed")
theme = (ROOT / "ui" / "fieldbook.css").read_text(encoding="utf-8")
st.html(f"<style>{theme}</style>")

instance_dir = ROOT / 'instance'
official = json.loads((instance_dir / 'instance.json').read_text(encoding='utf-8'))


def load_fieldbook_document():
    grid = np.load(instance_dir / f"grid_{official['instance_id']}.npy", allow_pickle=False)
    if grid.shape != (official['grid_size'], official['grid_size']):
        raise ValueError('Metadata and saved grid dimensions disagree.')
    rules = json.loads((instance_dir / 'rules.json').read_text(encoding='utf-8'))
    return dict(official, grid=grid.tolist(), rules=rules)


@st.cache_resource(show_spinner=False)
def get_city(payload):
    city = City.from_dict(json.loads(payload))
    city.prepare_heuristics()
    return city


data = load_fieldbook_document()
rules = data['rules']
slip_default = official['slip_probability']

st.html("""
<header class="fieldbook-hero">
  <h1>Autonomous Delivery Agent</h1>
</header>
""")

tab_plan, tab_game, tab_dispatcher = st.tabs(["Route planner", "Rival match", "LLM dispatcher"])
with tab_plan:
    controls, map_column = st.columns([1, 2.35], gap="medium")
    planner = controls.container(border=True, key="planner_controls")
    map_panel = map_column.container(border=True, key="map_panel")

with controls.expander("City and search settings"):
    with st.expander('Terrain and movement rules'):
        for name in TERRAINS:
            data['terrain_cost'][name] = st.number_input(
                name.title()+' entry cost', min_value=.1, max_value=100.0,
                value=float(data['terrain_cost'][name]), step=.1, key='cost_'+name,
            )
        rules['wind'] = st.toggle('Wind drift', value=rules['wind'], key='wind')
        rules['rush'] = st.toggle('Rush-hour costs', value=rules['rush'], key='rush')
        rules['rush_multiplier'] = st.number_input(
            'Rush multiplier', min_value=1.0, max_value=20.0,
            value=rules['rush_multiplier'], step=.5, key='rush_multiplier',
        )
        rules['start_phase'] = st.number_input(
            'Initial phase', min_value=0, max_value=rules['period']-1,
            value=rules['start_phase'], key='start_phase',
        )
        rules['express'] = st.toggle('Proposed express permit', value=rules['express'], key='express')
        st.caption('The express permit is a third-twist proposal awaiting instructor approval.')
    with st.expander('Search controls'):
        depth = st.number_input('Depth limit (DLS and IDS)', 0, 1000, 160, key='depth')
        limit = st.number_input('Expansion limit', 1, 1000000, 100000, key='limit')
        memory = st.number_input('Search memory limit (MiB)', .01, 512.0, 64.0, key='memory')
        seconds = st.number_input('Search time limit (seconds)', .1, 120.0, 15.0, key='seconds')


try:
    payload = json.dumps(data, sort_keys=True)
    city = get_city(payload)
except (ValueError, TypeError, KeyError, IndexError) as error:
    st.error(f'Check city settings: {error}')
    st.stop()


budget = dict(depth_limit=depth, max_expansions=limit, memory_mb=memory, time_limit=seconds)


def scene(records, frame, mode, map_city, *, key, rival=None):
    state = records[frame]['state'] if records else map_city.initial
    current = map_city.point(state[0])
    physical = [map_city.point(cell) for item in (records[:frame+1] if rival is not None else records) for cell in item['cells']]
    rival_path = [map_city.point(item['rival']) for item in records[:frame+1]] if rival is not None else []
    fig = go.Figure()
    if mode == '3D':
        rr, cc = np.indices(map_city.grid.shape)
        fig.add_scatter3d(x=cc.ravel(), y=rr.ravel(), z=np.where(map_city.grid.ravel()<0,.65,0),
            mode='markers', name='Terrain', marker=dict(symbol='square', size=4,
            color=[TERRAIN_COLORS[int(v)] for v in map_city.grid.ravel()]),
            text=[f'Base entry cost: {v:g}' for v in map_city.cost_map.ravel()],
            hovertemplate='Column %{x}, row %{y}<br>%{text}<extra></extra>')
        if physical:
            fig.add_scatter3d(x=[p[1] for p in physical], y=[p[0] for p in physical],
                z=[.12]*len(physical), mode='lines', name='Courier route', line=dict(color=COURIER_COLOR,width=5))
        if rival_path:
            fig.add_scatter3d(x=[p[1] for p in rival_path], y=[p[0] for p in rival_path],
                z=[.18]*len(rival_path), mode='lines', name='Rival route',
                line=dict(color=RIVAL_COLOR, width=5, dash='dash'))
        fig.add_scatter3d(x=[p[1] for p in map_city.stops], y=[p[0] for p in map_city.stops],
            z=[.24]*len(map_city.stops), mode='markers+text', name='Stops',
            text=[str(i+1)+(' ✓' if state[1]&(1<<i) else '') for i in range(len(map_city.stops))],
            marker=dict(color='#fff8f2',size=6,line=dict(color='#171717',width=2)))
        fig.add_scatter3d(x=[current[1]], y=[current[0]], z=[.35], mode='markers', name='Courier',
            marker=dict(color=COURIER_COLOR,size=8,symbol='diamond',line=dict(color='#fff',width=1)))
        fig.update_layout(scene=dict(xaxis_title='Column', yaxis=dict(title='Row',autorange='reversed'),
            zaxis=dict(visible=False), aspectmode='manual', aspectratio=dict(x=1,y=1,z=.2),
            camera=dict(eye=dict(x=1.3,y=-1.5,z=1.5))))
    else:
        cost = map_city.cost_map.copy()
        if map_city.rules.rush and state[2] in map_city.rules.rush_phases:
            cost *= map_city.rules.rush_multiplier
        names = ('Wall', 'Road', 'Grass', 'Mud', 'Water')
        scale = [(edge / len(names), TERRAIN_COLORS[kind])
                 for kind in TERRAIN_COLORS for edge in (kind+1, kind+2)]
        labels = [[names[kind+1] if kind < 0 else f'{names[kind+1]} · Entry cost {entry:g}'
                   for kind, entry in zip(terrain_row, cost_row)]
                  for terrain_row, cost_row in zip(map_city.grid, cost)]
        fig.add_heatmap(z=map_city.grid, zmin=-1.5, zmax=3.5, colorscale=scale,
                        colorbar=dict(tickvals=list(range(-1, 4)), ticktext=names),
                        text=labels, hovertemplate='Row %{y}, column %{x}<br>%{text}<extra></extra>',
                        name='Terrain')
        if physical:
            fig.add_scatter(x=[p[1] for p in physical],y=[p[0] for p in physical],mode='lines',
                            name='Courier route',line=dict(color=COURIER_COLOR,width=3))
        if rival_path:
            fig.add_scatter(x=[p[1] for p in rival_path], y=[p[0] for p in rival_path], mode='lines',
                            name='Rival route', line=dict(color=RIVAL_COLOR, width=3, dash='dash'))
        fig.add_scatter(x=[p[1] for p in map_city.stops],y=[p[0] for p in map_city.stops],mode='markers+text',
            text=[str(i+1) for i in range(len(map_city.stops))],textposition='top center',name='Stops',
            marker=dict(color='#fff8f2',size=10,line=dict(color='#171717',width=2)))
        fig.add_scatter(x=[current[1]],y=[current[0]],mode='markers',name='Courier',
                       marker=dict(color=COURIER_COLOR,size=12,symbol='diamond',line=dict(color='#fff',width=1)))
        fig.update_yaxes(autorange='reversed',scaleanchor='x')
        fig.update_xaxes(title='Column')
        fig.update_yaxes(title='Row')
    if rival is not None:
        row, col = map_city.point(rival)
        marker = dict(color=RIVAL_COLOR, size=10, symbol='x')
        if mode == '3D':
            fig.add_scatter3d(x=[col], y=[row], z=[.35], mode='markers', name='Rival', marker=marker)
        else:
            fig.add_scatter(x=[col], y=[row], mode='markers', name='Rival', marker=marker)
    fig.add_annotation(text=STAMP.replace(' | ', '<br>'),xref='paper',yref='paper',x=.5,y=-.12,
                       showarrow=False,font=dict(size=10),align='center')
    fig.update_layout(height=560,margin=dict(l=15,r=15,t=30,b=100),template='plotly_white',
                      paper_bgcolor='#ffffff', plot_bgcolor='#49372d', font=dict(color='#171717'),
                      legend=dict(orientation='h'),uirevision='official-city')
    st.plotly_chart(fig, width='stretch', key=key, config={'modeBarButtonsToRemove': ['toImage']})




def display_world(model):
    """Expose the original visualizers' inputs from the current OEL city."""
    return SimpleNamespace(grid=model.grid, n=model.width, start=model.start,
                           stops=model.stops, stations=(),
                           inst={'terrain_cost': dict(zip(TERRAINS, model.costs))})


def physical_route(model, records):
    return [model.point(cell) for record in records for cell in record['cells']]


def delivery_scene(model, records, *, map_city, key, autoplay=False):
    if records and model.height == model.width:
        show_delivery_scene(display_world(map_city), physical_route(model, records),
                            height=740, autoplay=autoplay)
    else:
        scene(records, 0, '3D', model, key=key)


choices = {
    'A* (own heuristic)': ('A*', 'RTT'),
    'A* (Manhattan farthest)': ('A*', 'Farthest'),
    'A* (Manhattan nearest)': ('A*', 'Nearest'),
    'Weighted A* (inadmissible)': ('A*', 'Weighted'),
    'UCS': ('UCS', 'RTT'),
    'BFS': ('BFS', 'RTT'),
    'Greedy best-first': ('Greedy', 'RTT'),
    'A* (NoTree ablation)': ('A*', 'NoTree'),
    'Depth-limited search': ('DLS', 'RTT'),
    'Iterative deepening': ('IDS', 'RTT'),
}

with planner:
    st.subheader('Plan a delivery')
    selected = st.selectbox('Algorithm', list(choices))
    algorithm, heuristic = choices[selected]
    stop_ids = list(range(1, len(city.stops) + 1))
    stops = st.multiselect('Parcels to deliver', stop_ids, default=stop_ids)
    phase = st.number_input('Departure phase', 0, city.rules.period-1, city.rules.start_phase)
    if heuristic == 'Weighted':
        st.caption('Weighted A* uses the benchmark weight of 4.')
    plan = st.button('Plan route', type='primary', width='stretch')

config = dict(stops=stops, algorithm=algorithm, heuristic=heuristic, phase=phase)
signature = json.dumps([payload, config, budget], sort_keys=True)
if plan or 'restored_plan' not in st.session_state:
    if stops:
        with planner, st.spinner('Planning the delivery route…'):
            route_city, result = run_proposal(city, config, budget)
        st.session_state.restored_plan = (signature, route_city, result)
    else:
        planner.warning('Select at least one parcel.')

saved = st.session_state.get('restored_plan')
records = []
route_city = city
with map_panel:
    st.subheader('Delivery map')
    if saved and saved[0] == signature:
        _, route_city, result = saved
        records = replay(route_city, result)
        if not records:
            st.warning(f"Search ended with status: {result['status']}. Check the limits or select fewer parcels.")
    else:
        st.info('Select **Plan route** to calculate the route for these settings.')

    visualization = st.radio('Map view', ['Route graph', '3D cost atlas'],
                             horizontal=True, label_visibility='collapsed')
    if visualization == '3D cost atlas':
        delivery_scene(route_city, records, map_city=city, key='rectangular_route')
    elif route_city.height == route_city.width:
        show_route_graph(display_world(city), physical_route(route_city, records), height=566)
    else:
        scene(records, 0, '2D', route_city, key='rectangular_route_graph')

with tab_plan:
    if records:
        st.subheader('Route results')
        metrics = st.columns(5)
        for col, label, value in zip(
            metrics, ('Route cost', 'Moves', 'Search time', 'Nodes expanded', 'Peak frontier'),
            (result['cost'], result['steps'], f"{result['runtime_ms']:.1f} ms",
             result['expanded'], result['frontier_peak']),
        ):
            col.metric(label, value)
    compare = st.expander('Compare searches')
    experiments = st.expander('Recorded experiments')

with compare:
    chosen = st.multiselect('Algorithms to compare',ALGORITHMS,default=['A*','UCS','Greedy'])
    if st.button('Compare selected searches'):
        rows=[]
        with st.spinner('Comparing selected algorithms...'):
            for name in chosen:
                result=search(city,name,heuristic,**budget)
                rows.append({k:v for k,v in result.items() if k not in ('route','actions')})
        st.session_state.comparison=(payload,rows)
    comparison=st.session_state.get('comparison')
    if comparison and comparison[0] == payload:
        st.dataframe([dict(row,Team=STAMP) for row in comparison[1]],hide_index=True)
        st.caption(STAMP)

with experiments:
    manifest_path = ROOT / 'results' / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig')) if manifest_path.is_file() else {}
    if (manifest.get('instance_id') == official['instance_id']
            and manifest.get('members') == [list(member) for member in MEMBERS]):
        for filename in ('algorithm_summary', 'heuristic_summary', 'memory_limits', 'twist_ablation'):
            path = ROOT / 'results' / f'{filename}.csv'
            if path.exists():
                st.subheader(filename.replace('_', ' ').title())
                with path.open(encoding='utf-8-sig', newline='') as source:
                    st.dataframe(list(csv.DictReader(source)), hide_index=True)
                st.caption(STAMP)
    else:
        st.info('Recorded experiments are pending for this instance.')

with tab_game:
    setup, arena = st.columns([1, 2.2], gap='medium')
    with setup.container(border=True, key='match_setup'):
        st.subheader('Match setup')
        method = st.radio('Search method', ['Alpha-Beta', 'Minimax'], horizontal=True)
        depths = range(2, 7)
        depth = st.radio('Rival search depth', depths, index=depths.index(official['adversary_search_depth']),
                         horizontal=True)
        slip_percent = st.slider('Slip probability', 0, 50, round(slip_default * 100), format='%d%%')
        slip = slip_percent / 100
        st.divider()
        st.session_state.setdefault('game_seed_value', 14781596)
        seed = st.number_input('Game seed', 0, 10**9, key='game_seed_value')
        st.button('New random seed', key='new_game_seed', width='stretch',
                  on_click=lambda: st.session_state.update(game_seed_value=secrets.randbelow(1_000_000_001)))
        start_match = st.button('Simulate one game', type='primary', width='stretch')

    game_signature = (payload, slip, seed, depth, method)
    with arena.container(border=True, key='match_arena'):
        if start_match:
            try:
                with st.spinner('Simulating the match…'):
                    game = play_game(city, seed=seed, slip_probability=slip, depth=depth,
                                     prune=method == 'Alpha-Beta', turns=100, kind=official['adversary'])
                st.session_state.restored_game = (game_signature, game)
            except ValueError as error:
                st.error(str(error))

        saved_game = st.session_state.get('restored_game')
        if saved_game and saved_game[0] == game_signature:
            game = saved_game[1]
            frames = game['frames']
            stats = dict(result={'Won': 'win', 'Intercepted': 'loss'}.get(game['outcome'], 'draw'),
                         why=game['outcome'], turns=len(frames)-1, cost=round(frames[-1]['cost'], 2),
                         slips=game['slips'])
            st.subheader('Match replay')
            metrics = st.columns([1.5, 1, 1, 1])
            for col, label, value in zip(metrics, ('Outcome', 'Turns', 'Travel cost', 'Slips'),
                                         (game['outcome'], stats['turns'], stats['cost'], stats['slips'])):
                col.metric(label, value)
            st.caption(f"{game['nodes']:,} search nodes · {game['cutoffs']:,} cutoffs")
            replay_view = st.radio('Replay view', ['3D cost atlas', '2D map'], horizontal=True, key='match_view')
            if replay_view == '3D cost atlas' and city.height == city.width:
                courier = [city.point(frames[0]['state'][0])]
                opponent = [city.point(frames[0]['rival'])]
                for frame in frames[1:]:
                    for cell in frame['cells']:
                        courier.append(city.point(cell))
                        opponent.append(opponent[-1])
                    next_rival = city.point(frame['rival'])
                    if next_rival != opponent[-1]:
                        courier.append(courier[-1])
                        opponent.append(next_rival)
                show_delivery_scene(display_world(city), courier, height=660, opponent_route=opponent,
                                    game_result=stats, autoplay=True)
            else:
                turn = st.slider('Match replay turn', 0, len(frames)-1, 0) if len(frames) > 1 else 0
                mode = '2D' if replay_view == '2D map' else '3D'
                scene(frames, turn, mode, city, key='game_replay', rival=frames[turn]['rival'])
        else:
            st.subheader('Match arena')
            st.caption(f"Rival · {official['adversary'].title()}")
            if saved_game:
                st.info('Simulate a match to see a replay with these settings.')
            if city.height == city.width:
                show_route_graph(display_world(city), [], height=490)
            else:
                scene([], 0, '2D', city, key='match_preview')

with tab_dispatcher:
    st.subheader('Ask the delivery dispatcher')
    st.caption('The configured language model can interpret a delivery request and call the route planner.')
    prompt = st.text_area('Delivery request', 'Deliver stops 1 and 3 using A*.',
                          key='llm_dispatch_request', max_chars=1000)
    dispatch_signature = (payload, prompt.strip(), tuple(budget.items()))
    if st.button('Ask dispatcher', type='primary', key='ask_llm_dispatcher'):
        st.session_state.pop('restored_dispatch', None)
        key = os.getenv('OPENAI_API_KEY')
        if not key:
            try:
                key = st.secrets.get('OPENAI_API_KEY')
            except FileNotFoundError:
                pass
        if not key:
            st.warning('Set OPENAI_API_KEY in Streamlit app secrets or the server environment.')
        else:
            try:
                with st.spinner('Asking the dispatcher to plan the delivery…'):
                    proposal = propose_route(prompt, city, key)
                    if proposal:
                        route_city, result = run_proposal(city, proposal, budget)
                        st.session_state.restored_dispatch = (dispatch_signature, proposal, route_city, result)
                if not proposal:
                    st.info('No route was proposed. Specify valid stop IDs, an algorithm, or a phase.')
            except (ValueError, RuntimeError) as error:
                st.error(str(error))
    dispatched = st.session_state.get('restored_dispatch')
    if dispatched and dispatched[0] == dispatch_signature:
        _, proposal, route_city, result = dispatched
        if result['cost'] is not None:
            st.success(f"Route planned: {result['steps']} moves, cost {result['cost']:g}.")
            trace = replay(route_city, result)
            st.subheader('3D delivery route')
            delivery_scene(route_city, trace, map_city=city, key='rectangular_dispatch', autoplay=True)
        else:
            st.warning(f"Search ended with status: {result['status']}.")
        with st.expander('Dispatcher tool trace'):
            st.json(proposal)


st.html(
    '<footer class="fieldbook-credit">'
    f'<div>Demo team · {html.escape(STAMP)}</div>'
    f'<div>Instance ID · <code>{html.escape(official["instance_id"])}</code></div>'
    '</footer>'
)
