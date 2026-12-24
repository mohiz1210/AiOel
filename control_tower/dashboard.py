"""Streamlit entry point for the separate semester-project workflows."""


import plotly.graph_objects as go
import streamlit as st

from control_tower import dispatcher
from control_tower.risk import DelayModel
from control_tower.routing import Router
from control_tower.scheduling import FleetProblem, generate_parcels
from control_tower.simulation import simulate_day
from hf_dispatch import token as hf_token
from team import STAMP
from ui.map_palette import COURIER_COLOR, RIVAL_COLOR, TERRAIN_COLORS


@st.cache_resource(show_spinner=False)
def project_router():
    return Router()


def show_map(router, paths=(), rivals=()):
    city = router.city
    scale = [(edge / 5, TERRAIN_COLORS[kind]) for kind in range(-1, 4) for edge in (kind + 1, kind + 2)]
    fig = go.Figure(go.Heatmap(z=city.grid, zmin=-1.5, zmax=3.5, colorscale=scale,
                              colorbar={'tickvals': [-1, 0, 1, 2, 3],
                                        'ticktext': ['Wall', 'Road', 'Grass', 'Mud', 'Water']}))
    for vehicle, path in paths:
        if path:
            rows, columns = zip(*path)
            fig.add_scatter(x=columns, y=rows, mode='lines+markers' if len(path) < 3 else 'lines',
                            name=f'Vehicle {vehicle}', line={'width': 3, 'color': COURIER_COLOR})
    for index, path in enumerate(rivals):
        rows, columns = zip(*path)
        fig.add_scatter(x=columns, y=rows, mode='lines+markers' if len(path) < 3 else 'lines',
                        legendgroup='rival', showlegend=index == 0, name='Rival',
                        line={'width': 3, 'color': RIVAL_COLOR, 'dash': 'dash'})
    fig.add_scatter(x=[city.start[1]], y=[city.start[0]], mode='markers', name='Depot',
                    marker={'symbol': 'square', 'size': 10, 'color': 'white', 'line': {'width': 2}})
    fig.update_xaxes(title='Column')
    fig.update_yaxes(title='Row', autorange='reversed', scaleanchor='x')
    fig.update_layout(height=485, margin={'t': 15, 'b': 55, 'l': 20, 'r': 20},
                      legend={'orientation': 'h'})
    fig.add_annotation(text=STAMP, xref='paper', yref='paper', x=.5, y=-.16, showarrow=False,
                       font={'size': 10})
    st.plotly_chart(fig, width='stretch', config={'modeBarButtonsToRemove': ['toImage']})


def show_network(model):
    roots = [node for node, parents in model.parents.items() if not parents]
    points = {node: (index, 2) for index, node in enumerate(roots)}
    points.update(congestion=(2.25, 1), delay=(1.5, 0))
    fig = go.Figure()
    for parent, child in model.edges():
        x, y = points[parent]
        next_x, next_y = points[child]
        fig.add_annotation(x=next_x, y=next_y, ax=x, ay=y, axref='x', ayref='y',
                           showarrow=True, standoff=20, startstandoff=18, arrowhead=2)
    fig.add_scatter(x=[p[0] for p in points.values()], y=[p[1] for p in points.values()],
                    text=[node.replace('_', ' ').title() for node in points], textposition='top center',
                    mode='markers+text', marker={'size': 30, 'color': '#693d28'}, hoverinfo='text')
    fig.update_xaxes(visible=False, range=[-.65, 3.65])
    fig.update_yaxes(visible=False, range=[-.35, 2.45])
    fig.update_layout(height=320, margin={'t': 25, 'b': 34, 'l': 10, 'r': 10})
    fig.add_annotation(text=STAMP, xref='paper', yref='paper', x=.5, y=-.09, showarrow=False,
                       font={'size': 10})
    st.plotly_chart(fig, width='stretch', config={'modeBarButtonsToRemove': ['toImage']})


def show_control_tower():
    router = project_router()
    st.subheader('Smart City Delivery Control Tower')
    st.caption(f"Instance {router.city.instance_id} · {STAMP}")
    tasks = ('Daily operations', 'Fleet scheduling', 'Delay risk', 'Project dispatcher')
    selected = st.radio('Control Tower workspace', tasks, horizontal=True, key='tower_workspace')
    if selected == tasks[0]:
        operations(router)
    elif selected == tasks[1]:
        scheduling(router)
    elif selected == tasks[2]:
        risk_analysis(router)
    else:
        dispatch(router)


def operations(router):
    form, view = st.columns([1, 2])
    with form, st.form('tower_operations'):
        seed = st.number_input('Day seed', 0, 10**9, 658)
        config = st.selectbox('Configuration', ('C0', 'C1', 'C2'), index=2,
                              format_func={'C0': 'C0 · OEL planning', 'C1': 'C1 · Add scheduling',
                                           'C2': 'C2 · Add risk-aware routing'}.get)
        disruptions = st.checkbox('Apply instance disruptions', True)
        run = st.form_submit_button('Run day', type='primary')
    with view:
        if run:
            st.session_state.pop('tower_day', None)
            try:
                with st.spinner('Scheduling and routing the fleet…'):
                    st.session_state.tower_day = simulate_day(router, seed, config, disruptions=disruptions)
            except (ValueError, ImportError) as error:
                st.error(str(error))
        result = st.session_state.get('tower_day')
        if result is None:
            show_map(router)
        else:
            for col, (key, value) in zip(st.columns(3), result.metrics().items()):
                col.metric(key, f'{value:.1%}' if key == 'On-time rate' else f'{value:g}')
            slots = sorted({row['Slot'] for row in result.deliveries})
            selected = st.selectbox('Map slot', slots) if slots else None
            rows = [row for row in result.deliveries if row['Slot'] == selected]
            show_map(router, ((row['Vehicle'], row['Route']) for row in rows),
                     (row['Rival route'] for row in rows if row['Rival route']))
    if result is not None:
        if result.changes:
            st.subheader('Disruptions and rescheduling')
            st.dataframe(result.changes, hide_index=True)
        st.subheader('Parcel outcomes')
        attempted = {row['Parcel']: {key: value for key, value in row.items() if key not in ('Route', 'Rival route')}
                     for row in result.deliveries}
        st.dataframe([attempted.get(parcel.id, {'Parcel': parcel.id, 'Status': 'Unscheduled', 'Team': STAMP})
                      for parcel in result.parcels], hide_index=True)


def scheduling(router):
    with st.form('tower_schedule_form'):
        first, second, third = st.columns(3)
        seed = first.number_input('Parcel seed', 0, 10**9, 658)
        dataset = second.radio('Load', ('Daily', 'Stress'))
        method = third.radio('Solver', ('Backtracking with MRV', 'Min-conflicts'))
        run = st.form_submit_button('Build schedule', type='primary')
    if run:
        with st.spinner('Solving the fleet schedule…'):
            parcels = generate_parcels(router, seed, stress=dataset == 'Stress')
            problem = FleetProblem(router, parcels)
            result = (problem.backtracking(limit=3000) if method == 'Backtracking with MRV'
                      else problem.min_conflicts(seed, limit=320))
            st.session_state.tower_schedule_result = (parcels, result)
    if 'tower_schedule_result' not in st.session_state:
        return
    parcels, result = st.session_state.tower_schedule_result
    for col, (label, value) in zip(st.columns(3), (
        ('Status', result.status), ('Assignments tried', result.attempts), ('Time', f'{result.seconds:.2f} s')
    )):
        col.metric(label, value)
    if result.status == 'Solved':
        st.dataframe([{'Parcel': parcel.id, 'Class': parcel.kind, 'Cell': str(parcel.location),
                       'Window': f'{parcel.earliest}–{parcel.latest}',
                       'Vehicle': result.assignments[parcel.id][0] + 1,
                       'Slot': result.assignments[parcel.id][1], 'Team': STAMP}
                      for parcel in parcels], hide_index=True)


def risk_analysis(router):
    model = DelayModel(router.settings['bn_extra_causes'])
    show_network(model)
    label = st.selectbox('Risk query', [query[0] for query in model.queries()])
    _, target, evidence = next(query for query in model.queries() if query[0] == label)
    st.caption(f'{model.observations:,} simulated training observations · {STAMP}')
    if st.button('Run exact inference and sampling', key='tower_inference'):
        try:
            exact = model.exact(target, evidence)
            rows = []
            for count in (1_000, 100_000):
                probability, accepted = model.rejection(target, evidence, count)
                rows.append({'Samples': count, 'Accepted': accepted, 'Estimate': probability,
                             'Exact': exact, 'Team': STAMP})
            st.dataframe(rows, hide_index=True)
        except ImportError:
            st.error('Install pgmpy from the project requirements to run exact inference.')
    with st.expander('Fitted probability tables'):
        st.dataframe([{**row, 'Team': STAMP} for row in model.probability_rows()], hide_index=True)


def dispatch(router):
    prompt = st.text_area('Request', value='Deliver stop 3 first, then stop 1.', key='tower_prompt', max_chars=1000)
    if st.button('Review tool proposal', type='primary', key='tower_propose'):
        st.session_state.pop('tower_proposal', None)
        api_key = hf_token()
        if not api_key:
            try:
                api_key = st.secrets.get('HF_TOKEN')
            except FileNotFoundError:
                pass
        if not api_key:
            st.info('Set HF_TOKEN in .env, the server environment, or Streamlit secrets.')
        else:
            try:
                st.session_state.tower_proposal = (prompt, *dispatcher.propose(router, prompt, api_key))
            except (ValueError, RuntimeError) as error:
                st.error(str(error))
    proposal = st.session_state.get('tower_proposal')
    if proposal and proposal[0] == prompt:
        _, name, arguments = proposal
        st.json({'tool': name, 'arguments': arguments})
        if st.button('Run validated tool', key='tower_execute'):
            try:
                with st.spinner('Running the validated tool…'):
                    st.json(dispatcher.execute(router, name, arguments))
            except (ValueError, RuntimeError, ImportError) as error:
                st.error(str(error))
