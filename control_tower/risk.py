"""Simulated delay observations, fitted binary CPDs, and rejection sampling."""

from itertools import product

import numpy as np


class DelayModel:
    def __init__(self, extra_causes, *, seed=79, observations=20_000):
        if observations < 2_000:
            raise ValueError('Fit the model with at least 2,000 simulated observations.')
        first, second = extra_causes
        self.parents = {
            'weather': (), 'rush_hour': (), first: (), second: (),
            'congestion': ('rush_hour', second),
            'delay': ('weather', 'rush_hour', 'congestion', first, second),
        }
        rng = np.random.default_rng(seed)
        samples = {
            'weather': rng.random(observations) < .28,
            'rush_hour': rng.random(observations) < .35,
            first: rng.random(observations) < .19,
            second: rng.random(observations) < .25,
        }
        samples['congestion'] = rng.random(observations) < (
            .08 + .55 * samples['rush_hour'] + .22 * samples[second]
        )
        signal = (-3.1 + 2.0 * samples['weather'] + .55 * samples['rush_hour']
                  + 1.65 * samples['congestion'] + 1.55 * samples[first] + .9 * samples[second])
        samples['delay'] = rng.random(observations) < (1 / (1 + np.exp(-signal)))
        self.observations = observations
        self.tables = {}
        for node, parents in self.parents.items():
            index = self.parent_index(samples, parents, observations)
            totals = np.bincount(index, minlength=2 ** len(parents))
            positives = np.bincount(index, weights=samples[node], minlength=len(totals))
            self.tables[node] = (positives + 1) / (totals + 2)
        self._inference = None

    @staticmethod
    def parent_index(samples, parents, count):
        index = np.zeros(count, dtype=int)
        for parent in parents:
            index = 2 * index + samples[parent]
        return index

    def validate(self, target, evidence):
        if target not in self.parents or target in evidence:
            raise ValueError('Choose a valid target not already supplied as evidence.')
        if any(node not in self.parents or type(value) not in (int, bool) or value not in (0, 1)
               for node, value in evidence.items()):
            raise ValueError('Evidence must use known nodes with binary values.')

    def exact(self, target, evidence):
        self.validate(target, evidence)
        if self._inference is None:
            from pgmpy.factors.discrete import TabularCPD
            from pgmpy.inference import VariableElimination
            from pgmpy.models import DiscreteBayesianNetwork

            network = DiscreteBayesianNetwork(self.edges())
            network.add_nodes_from(self.parents)
            for node, parents in self.parents.items():
                positive = self.tables[node]
                network.add_cpds(TabularCPD(node, 2, [1 - positive, positive],
                                            evidence=list(parents) or None,
                                            evidence_card=[2] * len(parents) or None))
            network.check_model()
            self._inference = VariableElimination(network)
        return float(self._inference.query([target], evidence=evidence, show_progress=False).values[1])

    def rejection(self, target, evidence, count, *, seed=658):
        self.validate(target, evidence)
        if count < 1:
            raise ValueError('Sample count must be positive.')
        rng = np.random.default_rng(seed)
        samples = {}
        for node, parents in self.parents.items():
            indexes = self.parent_index(samples, parents, count)
            samples[node] = rng.random(count) < self.tables[node][indexes]
        keep = np.ones(count, dtype=bool)
        for node, value in evidence.items():
            keep &= samples[node] == value
        accepted = int(keep.sum())
        return (float(samples[target][keep].mean()) if accepted else None), accepted

    def edges(self):
        return [(parent, node) for node, parents in self.parents.items() for parent in parents]

    def probability_rows(self):
        for node, parents in self.parents.items():
            for states, likelihood in zip(product((0, 1), repeat=len(parents)), self.tables[node]):
                yield {'Node': node, 'Parents': ', '.join(f'{key}={value}' for key, value in zip(parents, states)),
                       'P(false)': 1 - likelihood, 'P(true)': likelihood}

    def queries(self):
        independent_cause = next(node for node in self.parents if node not in ('weather', 'rush_hour')
                                 and not self.parents[node])
        return (
            ('Rainy rush hour', 'delay', {'weather': 1, 'rush_hour': 1}),
            ('No congestion', 'delay', {'congestion': 0}),
            ('Cause given delay', independent_cause, {'delay': 1}),
            ('Cause given delay and rain', independent_cause, {'delay': 1, 'weather': 1}),
        )
