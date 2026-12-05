from enum import Enum
import random


# --- 1. DECISION TREE ---
class ActionNode:
    def __init__(self, action):
        self.action = action

    def decide(self, s):
        return self.action


class DecisionNode:
    def __init__(self, cond, true_node, false_node):
        self.cond = cond
        self.true_node = true_node
        self.false_node = false_node

    def decide(self, s):
        if self.cond(s):
            return self.true_node.decide(s)
        return self.false_node.decide(s)


def make_decision_tree():
    # cek amunisi pas ketemu musuh
    combat_ammo = DecisionNode(
        lambda s: s["ammo"] > 0,
        ActionNode("ATTACK"),
        ActionNode("TAKE_COVER_RELOAD"),
    )

    # cek jarak musuh
    near_enemy = DecisionNode(
        lambda s: s["enemy_seen"] and s["enemy_dist"] <= 12,
        combat_ammo,
        DecisionNode(
            lambda s: s["hunger"] >= 75 and s["food"] > 0,
            ActionNode("EAT"),
            ActionNode("SCAVENGE"),
        ),
    )

    # prioritas utama: darah kritis
    root = DecisionNode(
        lambda s: s["hp"] < 30 and s["medkit"] > 0,
        ActionNode("HEAL"),
        near_enemy,
    )
    return root


# --- 2. BEHAVIOUR TREE ---
class Status(Enum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    RUNNING = "RUNNING"


class Selector:
    def __init__(self, nodes):
        self.nodes = nodes

    def run(self, s):
        for n in self.nodes:
            res = n.run(s)
            if res in (Status.SUCCESS, Status.RUNNING):
                return res
        return Status.FAILURE


class Sequence:
    def __init__(self, nodes):
        self.nodes = nodes

    def run(self, s):
        for n in self.nodes:
            res = n.run(s)
            if res in (Status.FAILURE, Status.RUNNING):
                return res
        return Status.SUCCESS


class Check:
    def __init__(self, fn):
        self.fn = fn

    def run(self, s):
        return Status.SUCCESS if self.fn(s) else Status.FAILURE


class Task:
    def __init__(self, fn):
        self.fn = fn

    def run(self, s):
        return self.fn(s)


def heal_task(s):
    if s["hp"] >= 80 or s["medkit"] <= 0:
        return Status.FAILURE
    s["hp"] = min(100, s["hp"] + 25)
    s["medkit"] -= 1
    # kalau HP belum aman, anggap masih proses lanjut
    return Status.RUNNING if s["hp"] < 70 else Status.SUCCESS


def shoot_task(s):
    if not s["enemy_seen"] or s["ammo"] <= 0:
        return Status.FAILURE
    s["ammo"] -= 1
    s["stamina"] = max(0, s["stamina"] - 5)
    return Status.RUNNING if s["ammo"] > 0 else Status.SUCCESS


def gather_task(s):
    s["hunger"] = min(100, s["hunger"] + 3)
    s["stamina"] = min(100, s["stamina"] + 5)
    return Status.SUCCESS


def make_behaviour_tree():
    heal_seq = Sequence([
        Check(lambda s: s["hp"] < 35),
        Check(lambda s: s["medkit"] > 0),
        Task(heal_task),
    ])

    attack_seq = Sequence([
        Check(lambda s: s["enemy_seen"]),
        Check(lambda s: s["ammo"] > 0),
        Check(lambda s: s["stamina"] >= 10),
        Task(shoot_task),
    ])

    return Selector([heal_seq, attack_seq, Task(gather_task)])


# --- 3. FUZZY LOGIC ---
def clip(x, low=0.0, high=1.0):
    return max(low, min(high, x))


def low_hp_mf(hp):
    # penuh di <= 20, turun sampai 0 di 50
    return clip((50 - hp) / 30)


def mid_hp_mf(hp):
    # puncak di 50, lebar 30 ke kiri-kanan
    return max(0.0, 1.0 - abs(hp - 50) / 30)


def high_hp_mf(hp):
    # mulai naik dari 50, penuh di >= 80
    return clip((hp - 50) / 30)


def near_enemy_mf(dist):
    # makin dekat makin tinggi nilainya
    return clip((15 - dist) / 12)


def hungry_mf(hunger):
    return clip((hunger - 40) / 60)


def fuzzy_decide(hp, hunger, dist):
    hp_l = low_hp_mf(hp)
    hp_m = mid_hp_mf(hp)
    hp_h = high_hp_mf(hp)
    near = near_enemy_mf(dist)
    lapar = hungry_mf(hunger)

    scores = {
        "RETREAT": min(hp_l, near),
        "DEFEND": min(hp_m, near),
        "ATTACK": min(hp_h, near),
        "SEARCH_FOOD": min(lapar, 1.0 - near),
    }

    if max(scores.values()) == 0:
        return "PATROL", scores

    # kalau skor seri, dahulukan bertahan hidup
    prio = {
        "RETREAT": 4,
        "SEARCH_FOOD": 3,
        "DEFEND": 2,
        "ATTACK": 1,
    }
    best = max(scores, key=lambda k: (scores[k], prio[k]))
    return best, scores


# --- 4. MARKOV SYSTEM ---
states = ["PATROL", "COMBAT", "LOOT", "RETREAT"]
trans_prob = {
    "PATROL":  [0.55, 0.25, 0.15, 0.05],
    "COMBAT":  [0.10, 0.60, 0.05, 0.25],
    "LOOT":    [0.45, 0.10, 0.40, 0.05],
    "RETREAT": [0.35, 0.05, 0.20, 0.40],
}


def next_markov_state(curr, rng):
    return rng.choices(states, weights=trans_prob[curr], k=1)[0]


def next_dist(dist_vec):
    mat = [trans_prob[st] for st in states]
    out = []
    for col in range(len(states)):
        val = sum(dist_vec[row] * mat[row][col] for row in range(len(states)))
        out.append(val)
    return out


# --- UJI COBA ---
if __name__ == "__main__":
    npc = {
        "hp": 65,
        "stamina": 50,
        "hunger": 45,
        "ammo": 10,
        "food": 1,
        "medkit": 1,
        "enemy_seen": True,
        "enemy_dist": 9,
    }

    dt = make_decision_tree()
    print("Decision Tree:", dt.decide(npc))

    bt = make_behaviour_tree()
    print("Behaviour Tree:", bt.run(npc))

    fz_act, fz_val = fuzzy_decide(npc["hp"], npc["hunger"], npc["enemy_dist"])
    print("Fuzzy Logic:", fz_act, {k: round(v, 2) for k, v in fz_val.items()})

    rng = random.Random(42)
    cur = "PATROL"
    dist = [1.0, 0.0, 0.0, 0.0]
    for i in range(5):
        cur = next_markov_state(cur, rng)
        dist = next_dist(dist)
        print(f"Markov step {i+1}: state={cur}, dist={[round(x, 3) for x in dist]}")