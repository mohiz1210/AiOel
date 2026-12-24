"""Streamlit entry point for the separate semester-project workflows."""


import plotly.graph_objects as go
import streamlit as st

from control_tower import dispatcher
from control_tower.map_replay import show_map
from control_tower.risk import DelayModel
from control_tower.routing import Router
from control_tower.scheduling import FleetProblem, generate_parcels
from control_tower.simulation import simulate_day
from hf_dispatch import token as hf_token
from team import STAMP


@st.cache_resource(show_spinner=False)
def project_router():
    return Router()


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
    with st.form('tower_operations'):
        first, second, third = st.columns([1, 2, 1])
        seed = first.number_input('Day seed', 0, 10**9, 658)
        config = second.selectbox('Configuration', ('C0', 'C1', 'C2'), index=2,
                                  format_func={'C0': 'C0 · OEL planning', 'C1': 'C1 · Add scheduling',
                                               'C2': 'C2 · Add risk-aware routing'}.get)
        disruptions = third.checkbox('Apply instance disruptions', True)
        run = st.form_submit_button('Run day', type='primary')
    if run:
        for key in ('tower_day', 'tower_map_slot'):
            st.session_state.pop(key, None)
        try:
            with st.spinner('Scheduling and routing the fleet…'):
                st.session_state.tower_day = simulate_day(router, seed, config, disruptions=disruptions)
        except (ValueError, ImportError) as error:
            st.error(str(error))
    result = st.session_state.get('tower_day')
    if result is None:
        show_map(router.city, message='Run a day to replay vehicle and rival movement.')
        return

    for col, (key, value) in zip(st.columns(3), result.metrics().items()):
        col.metric(key, f'{value:.1%}' if key == 'On-time rate' else f'{value:g}')
    trips = {row['Parcel']: row for row in result.deliveries if row.get('Replay')}
    if trips:
        # Start with a trip where both actors move so their paths are visible right away.
        def replay_priority(trip):
            frames = trip['Replay']
            vehicle, rival = zip(*frames)
            has_chase = len(set(vehicle)) > 1 and len(set(rival) - {None}) > 1
            return has_chase, len(frames)

        slots = sorted({trip['Slot'] for trip in trips.values()})
        slot_col, trip_col = st.columns([1, 3])
        first_trip = max(trips.values(), key=replay_priority)
        slot = slot_col.selectbox('Map slot', slots, index=slots.index(first_trip['Slot']), key='tower_map_slot')
        in_slot = [key for key, trip in trips.items() if trip['Slot'] == slot]
        locations = {parcel.id: parcel.location for parcel in result.parcels}
        default = max(in_slot, key=lambda key: replay_priority(trips[key]))
        selected = trip_col.selectbox(
            'Delivery trip', in_slot, index=in_slot.index(default),
            format_func=lambda key: f"Vehicle {trips[key]['Vehicle']} → {locations[key]}",
        )
        show_map(router.city, trip=trips[selected], destination=locations[selected])
    else:
        show_map(router.city, message='Run a day again to load movement for the map.' if result.deliveries
                 else 'No deliveries were attempted for this run.')

    if result.changes:
        st.subheader('Disruptions and rescheduling')
        st.dataframe(result.changes, hide_index=True)
    st.subheader('Parcel outcomes')
    attempted = {row['Parcel']: {key: value for key, value in row.items()
                                if key not in ('Route', 'Rival route', 'Replay')} for row in result.deliveries}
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
