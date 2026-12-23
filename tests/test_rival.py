import numpy as np
import pytest

from engine import City, Rules, load_official
from rival import RivalGame, play_game


def test_interceptor_takes_a_legal_detour_around_a_wall():
    city = City(
        np.array([[0, 0, 0], [0, -1, 0], [0, -1, 0]]),
        (1, 4, 7, 9), (2, 2), ((0, 2),),
        Rules(wind=False, rush=False, express=False),
    )
    rival = RivalGame(city, kind='interceptor')
    # The only pursuable first step increases Manhattan distance to the courier.
    assert city.point(rival.rival_reply(city.initial, city.cell((2, 0)))) == (1, 0)


@pytest.mark.parametrize('prune', [False, True], ids=['minimax', 'alpha-beta'])
def test_default_interceptor_match_does_not_stall_at_the_corner(prune):
    city = load_official()
    game = play_game(city, seed=14781596, slip_probability=.25, depth=5,
                     prune=prune, turns=100, kind='interceptor')
    positions = [frame['rival'] for frame in game['frames']]

    assert game['outcome'] == 'Intercepted'
    assert len(set(positions)) > 10
    assert all(next_cell in (cell, *city._adj[cell])
               for cell, next_cell in zip(positions, positions[1:]))
