"""Reuse the OEL engine with independent project inputs and costs."""

from dataclasses import replace
from functools import lru_cache

import numpy as np

from engine import City, load_official, replay, search
from oel_instance import make_instance, make_project_extension
from team import CMS_IDS


class RiskCity(City):
    def __init__(self, original, start, goals, phase, risk, blocked, relaxed=False):
        grid = original.grid.copy()
        for cell in blocked:
            grid[cell] = -1
        self.risk = risk
        rules = replace(original.rules, start_phase=phase)
        if relaxed:
            rules = replace(rules, wind=False, rush=False, express=False, period=1, start_phase=0,
                            wind_vectors=((0, 0),), rush_phases=())
        super().__init__(grid, original.costs, start, goals, rules, original.instance_id)

    def vector_cost_map(self):
        base = super().vector_cost_map()
        if self.risk is not None:
            return base * self.risk
        return base


class Router:
    def __init__(self):
        self.city = load_official()
        self.metadata, _ = make_instance(CMS_IDS)
        self.settings = make_project_extension(CMS_IDS)
        self.slip_probability = self.metadata['slip_probability']
        self._cost = lru_cache(maxsize=4096)(self._measure_cost)

    def plan(self, start, goals, *, phase=None, risk=None, blocked=()):
        """Return the OEL result and checked replay for an independent city."""
        phase = self.city.rules.start_phase if phase is None else phase
        model = RiskCity(self.city, start, tuple(goals), phase, risk, blocked)
        result = search(model, max_expansions=50_000, time_limit=5)
        return model, result, replay(model, result)

    def _measure_cost(self, start, goal):
        if start == goal:
            return 0.0
        model = RiskCity(self.city, start, (goal,), 0, None, (), relaxed=True)
        result = search(model, max_expansions=50_000, time_limit=5)
        return float('inf') if result['cost'] is None else result['cost']

    def cost(self, start, goal):
        return self._cost(tuple(start), tuple(goal))

    def risk_multipliers(self, probabilities):
        """Apply the configured lambda by corridor to road cells."""
        probabilities = np.asarray(probabilities, dtype=float)
        if probabilities.shape != (2,) or not np.all((0 <= probabilities) & (probabilities <= 1)):
            raise ValueError('Provide west and east delay probabilities between zero and one.')
        east = np.arange(self.city.width) >= self.city.width // 2
        values = 1 + self.settings['risk_lambda'] * probabilities[east.astype(int)]
        return np.where(self.city.grid == 0, values, 1.0)
