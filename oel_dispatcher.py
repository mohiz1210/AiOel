"""Convert a natural-language request into validated OEL search arguments."""
import json
import os

from engine import ALGORITHMS, DEFAULT_HEURISTIC, HEURISTICS, City, search


def validate_proposal(proposal, city):
    if not isinstance(proposal, dict) or set(proposal) != {'stops', 'algorithm', 'heuristic', 'phase'}:
        raise ValueError('The dispatcher returned an invalid route request.')
    stops = proposal['stops']
    if (not isinstance(stops, list) or not stops
            or any(type(stop) is not int or not 1 <= stop <= len(city.stops) for stop in stops)
            or len(set(stops)) != len(stops)):
        raise ValueError('Stop IDs must be unique and belong to the active city.')
    if proposal['algorithm'] not in ALGORITHMS or proposal['heuristic'] not in HEURISTICS:
        raise ValueError('The dispatcher chose an unsupported search or heuristic.')
    phase = proposal['phase']
    if type(phase) is not int or not 0 <= phase < city.rules.period:
        raise ValueError('The departure phase is outside the active city schedule.')
    return proposal


def propose_route(prompt, city, api_key):
    from openai import APIError, OpenAI

    if not 1 <= len(prompt.strip()) <= 1000:
        raise ValueError('Enter a delivery request up to 1,000 characters.')
    properties = {
        'stops': {'type': 'array', 'items': {'type': 'integer'}},
        'algorithm': {'type': 'string', 'enum': ALGORITHMS},
        'heuristic': {'type': 'string', 'enum': HEURISTICS},
        'phase': {'type': 'integer'},
    }
    tool = {
        'type': 'function', 'name': 'plan_route', 'strict': True,
        'description': 'Plan an unordered set of deliveries from the current depot.',
        'parameters': {'type': 'object', 'properties': properties,
                       'required': list(properties), 'additionalProperties': False},
    }
    instructions = (
        f'Valid stops are 1 through {len(city.stops)}. Valid phases are 0 through '
        f'{city.rules.period - 1}. Default to all stops, A*, {DEFAULT_HEURISTIC} and phase {city.rules.start_phase}. '
        'Only call the tool for a supported route request. Never guess invalid IDs or phases. '
        'If the user requires a particular stop order or a different depot, do not call the tool.'
    )
    try:
        with OpenAI(api_key=api_key, timeout=25, max_retries=0) as client:
            response = client.responses.create(
                model=os.getenv('OPENAI_MODEL', 'gpt-6.1-terra'), input=prompt.strip(),
                instructions=instructions, tools=[tool], parallel_tool_calls=False,
                store=False, max_output_tokens=700, reasoning={'effort': 'none'},
            )
    except APIError as error:
        raise RuntimeError('OpenAI could not process the request. Check the server key and model access.') from error
    if response.status != 'completed':
        raise RuntimeError('The model response did not complete.')
    calls = [item for item in response.output if item.type == 'function_call']
    if not calls:
        return None
    if len(calls) != 1 or calls[0].name != 'plan_route':
        raise ValueError('The dispatcher returned an unsupported tool call.')
    return validate_proposal(json.loads(calls[0].arguments), city)


def run_proposal(city, proposal, budget):
    proposal = validate_proposal(proposal, city)
    config = city.to_dict()
    config['delivery_stops'] = [config['delivery_stops'][stop - 1] for stop in proposal['stops']]
    config['rules']['start_phase'] = proposal['phase']
    selected_city = City.from_dict(config)
    return selected_city, search(selected_city, proposal['algorithm'], proposal['heuristic'], **budget)
