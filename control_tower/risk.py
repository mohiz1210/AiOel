"""Simulated delay observations, fitted binary CPDs, and rejection sampling."""

from itertools import product

import numpy as np


class DelayModel:
    def __init__(self, extra_causes, *, seed=79, observations=20_000):
        if observations < 2_000:
            raise ValueError('Fit the model with at least 2,000 simulated observations.')
        extras = list(dict.fromkeys(c for c in extra_causes if c not in ('weather', 'rush_hour', 'congestion', 'delay')))
        if not extras:
            raise ValueError('Provide at least one extra cause.')
        congestion_extras = tuple(extras[1::2]) if len(extras) >= 2 else (extras[0],)
        self.parents = {'weather': (), 'rush_hour': ()}
        for cause in extras:
            self.parents[cause] = ()
        self.parents['congestion'] = ('rush_hour', *congestion_extras)
        self.parents['delay'] = ('weather', 'rush_hour', 'congestion', *extras)
        rng = np.random.default_rng(seed)
        samples = {
            'weather': rng.random(observations) < .28,
            'rush_hour': rng.random(observations) < .35,
        }
        for idx, cause in enumerate(extras):
            rate = .19 if idx % 2 == 0 else .25
            samples[cause] = rng.random(observations) < rate
        congestion_prob = .08 + .55 * samples['rush_hour']
        for cause in congestion_extras:
            congestion_prob = congestion_prob + (.22 / len(congestion_extras)) * samples[cause]
        samples['congestion'] = rng.random(observations) < np.clip(congestion_prob, 0.0, 0.98)
        signal = -3.1 + 2.0 * samples['weather'] + .55 * samples['rush_hour'] + 1.65 * samples['congestion']
        for idx, cause in enumerate(extras):
            weight = 1.55 if idx % 2 == 0 else .9
            signal = signal + weight * samples[cause]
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
