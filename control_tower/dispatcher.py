"""Natural-language tool selection with explicit argument validation."""

import json
import os

from control_tower.risk import DelayModel
from control_tower.scheduling import FleetProblem, generate_parcels
from control_tower.simulation import simulate_day


REQUESTS = (
    ('Plan a route to stop 2.', 'plan_route', {'stops': [2]}),
    ('Deliver stop 3 first, then stop 1.', 'plan_route', {'stops': [3, 1]}),
    ('Plan deliveries to all four stops.', 'plan_route', {'stops': [1, 2, 3, 4]}),
    ('Simulate a normal delivery day with seed 658.', 'simulate', {'seed': 658, 'disruptions': False}),
    ('Run a day with the generated disruptions, seed 23.', 'simulate', {'seed': 23, 'disruptions': True}),
    ('Reschedule seed 658 around a depot closure in slot 2.', 'reschedule', {'seed': 658, 'closed_slot': 2}),
    ('For seed 5, revise the schedule if the depot is closed in slot 0.', 'reschedule', {'seed': 5, 'closed_slot': 0}),
    ('What is the chance of delay with rain and rush hour?', 'query_risk', {'weather': 1, 'rush_hour': 1, 'congestion': -1}),
    ('Is the east corridor risky now?', 'query_risk', {'weather': -1, 'rush_hour': -1, 'congestion': 1}),
    ('What is the chance of delay if there is no congestion?', 'query_risk', {'weather': -1, 'rush_hour': -1, 'congestion': 0}),
)


def tools(router):
    integer = {'type': 'integer'}
    seed = dict(integer, minimum=0, maximum=10**9, description='Seed, default 658 if unspecified')
    binary = dict(integer, enum=[-1, 0, 1], description='-1 unknown, 0 false, 1 true')
    stop_id = dict(integer, minimum=1, maximum=len(router.city.stops))
    forms = {
        'plan_route': ('Plan deliveries in the given order; use every stop if unspecified.',
                       {'stops': {'type': 'array', 'items': stop_id}}),
        'simulate': ('Run an internal demo day; disruptions default to false.',
                     {'seed': seed, 'disruptions': {'type': 'boolean'}}),
        'reschedule': ('Recompute a day schedule around a depot closure for one slot.',
                       {'seed': seed, 'closed_slot': dict(integer, minimum=0,
                                                         maximum=router.settings['horizon_slots'] - 1)}),
        'query_risk': ('Compute delay risk. East corridor implies current congestion; west implies no congestion.',
                       {'weather': binary, 'rush_hour': binary, 'congestion': binary}),
    }
    return [
        {'type': 'function', 'name': name, 'description': description, 'strict': True,
         'parameters': {'type': 'object', 'properties': properties, 'required': list(properties),
                        'additionalProperties': False}}
        for name, (description, properties) in forms.items()
    ]


def validate(router, name, arguments):
    expected = {tool['name']: tool['parameters']['properties'] for tool in tools(router)}
    if name not in expected or not isinstance(arguments, dict) or set(arguments) != set(expected[name]):
        raise ValueError('Unsupported tool or argument names.')
    for key, rules in expected[name].items():
        value = arguments[key]
        if rules['type'] == 'boolean' and type(value) is bool:
            continue
        if rules['type'] == 'integer' and type(value) is int:
            if 'enum' in rules and value in rules['enum']:
                continue
            if 'minimum' in rules and rules['minimum'] <= value <= rules['maximum']:
                continue
        if rules['type'] == 'array' and isinstance(value, list) and value:
            if (all(type(stop) is int and 1 <= stop <= len(router.city.stops) for stop in value)
                    and len(set(value)) == len(value)):
                continue
        raise ValueError(f'Invalid tool argument: {key}.')


def propose(router, prompt, api_key):
    from openai import APIError, OpenAI

    if not 1 <= len(prompt.strip()) <= 1000:
        raise ValueError('Enter a dispatcher request of up to 1,000 characters.')
    try:
        with OpenAI(api_key=api_key, timeout=25, max_retries=0) as client:
            response = client.responses.create(
                model=os.getenv('OPENAI_MODEL', 'gpt-6.1-terra'), input=prompt.strip(),
                instructions='Select one internal delivery tool. Leave all risk evidence unknown unless stated '
                             'or implied by an east or west corridor. Preserve an explicitly requested stop order. '
                             'Do not invent identifiers and do not call a tool for unrelated requests.',
                tools=tools(router), parallel_tool_calls=False, max_output_tokens=600, store=False,
            )
    except APIError as error:
        raise RuntimeError('Dispatcher request failed. Check API configuration and model access.') from error
    if response.status != 'completed':
        raise RuntimeError('The dispatcher did not complete the request.')
    calls = [item for item in response.output if item.type == 'function_call']
    if len(calls) != 1:
        raise ValueError('The request did not resolve to exactly one delivery tool.')
    arguments = json.loads(calls[0].arguments)
    validate(router, calls[0].name, arguments)
    return calls[0].name, arguments


def execute(router, name, arguments):
    validate(router, name, arguments)
    if name == 'query_risk':
        evidence = {key: value for key, value in arguments.items() if value != -1}
        model = DelayModel(router.settings['bn_extra_causes'])
        return {'delay_probability': model.exact('delay', evidence), 'evidence': evidence}
    if name == 'simulate':
        day = simulate_day(router, arguments['seed'], disruptions=arguments['disruptions'])
        return {**day.metrics(), 'changes': list(day.changes)}
    if name == 'reschedule':
        parcels = generate_parcels(router, arguments['seed'])
        schedule = FleetProblem(router, parcels, closed=(arguments['closed_slot'],)).backtracking(limit=3000)
        return {'status': schedule.status, 'scheduled': len(schedule.assignments),
                'depot_launches': schedule.launches}
    city = router.city
    position, phase = city.start, city.rules.start_phase
    path, cost = [position], 0
    for stop_id in arguments['stops']:
        goal = city.stops[stop_id - 1]
        if position == goal:
            continue
        model, result, trace = router.plan(position, (goal,), phase=phase)
        if not trace:
            return {'status': result['status'], 'partial_route': path}
        path.extend(model.point(cell) for row in trace[1:] for cell in row['cells'])
        end = trace[-1]['state']
        position, phase = model.point(end[0]), end[2]
        cost += result['cost']
    return {'status': 'Solved', 'ordered_stops': arguments['stops'], 'cost': cost, 'route': path}
