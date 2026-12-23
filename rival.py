"""Local alternating game with handwritten Minimax and Alpha-Beta."""
from collections import deque
from math import inf
from random import Random
from time import perf_counter
from engine import City

WEIGHTS=dict(progress=-1.0,safety=2.5,delivered=60.0,mobility=.5)


class RivalGame:
    def __init__(self,city,weights=None,kind='chaser'):
        self.city=city;self.weights=dict(weights or WEIGHTS);self.kind=kind
        if set(self.weights)!=set(WEIGHTS):raise ValueError('Provide exactly four evaluation features.')
        self.city.prepare_heuristics()

    def distance(self,a,b):
        ar,ac=self.city.point(a);br,bc=self.city.point(b)
        return abs(ar-br)+abs(ac-bc)

    def evaluate(self,state,rival):
        cell,mask,phase,permit=state
        if cell==rival:return -100000.0
        if mask==self.city.goal:return 100000.0
        remaining=[self.city.cell(s) for i,s in enumerate(self.city.stops) if not mask&(1<<i)]
        target=min(remaining,key=lambda p:self.distance(cell,p))
        gap=self.distance(cell,rival)
        safety=gap if self.kind=='chaser' else (self.distance(rival,target) if self.kind=='blocker'
                                               else .5*(gap+self.distance(rival,target)))
        features=dict(progress=self.city.estimate(state),safety=min(8,safety),
                      delivered=mask.bit_count(),mobility=len(self.city._adj[cell]))
        return sum(self.weights[key]*value for key,value in features.items())

    def choose(self,state,rival,depth=6,prune=True,max_nodes=300000):
        if not 1<=depth<=8:raise ValueError('Game depth must be 1..8.')
        started=perf_counter();nodes=cutoffs=0
        cr,cc=self.city.point(state[0])
        def inside(cell):
            r,c=self.city.point(cell)
            return abs(r-cr)<=3 and abs(c-cc)<=3
        def children(courier,opponent,courier_turn):
            if courier_turn:
                result=[(target,opponent,action,cost,opponent in action[0].cells)
                        for target,cost,action in self.city.successors(courier)
                        if inside(target[0]) and all(inside(c) for c in action[0].cells)]
            else:
                result=[(courier,p,None,0,False) for p in (opponent,*self.city._adj[opponent])]
            if prune:
                result.sort(key=lambda child:self.evaluate(child[0],child[1]),reverse=courier_turn)
            return result
        class NodeLimit(Exception):
            """A bounded game tree was not fully evaluated."""
        def visit(courier,opponent,left,turn,alpha,beta,captured=False):
            nonlocal nodes,cutoffs
            nodes+=1
            if nodes>max_nodes:raise NodeLimit()
            if captured or courier[0]==opponent:return -100000.0,None
            if courier[1]==self.city.goal:return 100000.0,None
            if left==0:return self.evaluate(courier,opponent),None
            best=-inf if turn else inf;selected=None
            for a,b,action,cost,capture in children(courier,opponent,turn):
                value,_=visit(a,b,left-1,not turn,alpha,beta,capture)
                if (turn and value>best) or (not turn and value<best):
                    best=value;selected=(a,b,action,cost)
                if turn:alpha=max(alpha,best)
                else:beta=min(beta,best)
                if prune and alpha>=beta:cutoffs+=1;break
            return best,selected
        try:
            value,selected=visit(state,rival,depth,True,-inf,inf)
            status='Solved'
        except NodeLimit:
            value=selected=None;status='Node limit'
        return dict(status=status,value=value,choice=selected,nodes=nodes,cutoffs=cutoffs,
                    depth=depth,method='Alpha-Beta' if prune else 'Minimax',
                    runtime_ms=(perf_counter()-started)*1000)

    def walking_distances(self, target):
        """Count moves to the target through free cells, including detours around walls."""
        distances = {target: 0}
        pending = deque([target])
        while pending:
            cell = pending.popleft()
            for neighbor in self.city._adj[cell]:
                if neighbor not in distances:
                    distances[neighbor] = distances[cell] + 1
                    pending.append(neighbor)
        return distances

    def rival_reply(self, state, rival):
        courier, mask, _, _ = state
        neighbors = self.city._adj[rival]
        if courier == rival or not neighbors:
            return rival
        if courier in neighbors:
            return courier
        pursuit = self.walking_distances(courier)
        if self.kind == 'chaser':
            return min(neighbors, key=pursuit.__getitem__)

        remaining = [self.city.cell(stop) for i, stop in enumerate(self.city.stops) if not mask & (1 << i)]
        target = min(remaining, key=pursuit.__getitem__, default=courier)
        delivery = self.walking_distances(target)
        if self.kind == 'blocker' and rival != target:
            return min(neighbors, key=lambda cell: (delivery[cell], pursuit[cell]))
        return min(neighbors, key=lambda cell: (pursuit[cell], delivery[cell]))


def play_game(city: City, *, seed: int, slip_probability: float, depth: int,
              prune: bool, turns: int, kind: str) -> dict:
    """Play on the current planner's transition graph and record each turn."""
    rng = Random(seed)
    game = RivalGame(city, kind=kind)
    state = city.initial
    candidates = sorted(city.component - {state[0]})
    if not candidates:
        raise ValueError('The rival needs a second reachable cell.')
    nearby = [cell for cell in candidates if 3 <= game.distance(state[0], cell) <= 5]
    rival = rng.choice(nearby or candidates)
    frames = [dict(state=state, rival=rival, cells=(state[0],), action='Start', cost=0.0)]
    outcome = 'Won' if state[1] == city.goal else 'Turn limit'
    nodes = cutoffs = slips = 0

    for _ in range(turns if outcome != 'Won' else 0):
        decision = game.choose(state, rival, depth, prune, max_nodes=20000)
        nodes += decision['nodes']
        cutoffs += decision['cutoffs']
        if decision['choice'] is None:
            outcome = decision['status']
            break
        target, _, action, charge = decision['choice']
        if rng.random() < slip_probability:
            alternatives = [edge for edge in city.successors(state) if edge[0] != target]
            if alternatives:
                target, charge, action = rng.choice(alternatives)
                slips += 1
        state = target
        move, _ = action
        if rival in move.cells:
            outcome = 'Intercepted'
        elif state[1] == city.goal:
            outcome = 'Won'
        else:
            rival = game.rival_reply(state, rival)
            if state[0] == rival:
                outcome = 'Intercepted'
        frames.append(dict(state=state, rival=rival, cells=move.cells,
                           action=move.action, cost=frames[-1]['cost'] + charge))
        if outcome != 'Turn limit':
            break

    return dict(outcome=outcome, frames=frames, nodes=nodes, cutoffs=cutoffs, slips=slips)
