"""Replay the LAC rank-bound ablation using the frozen USC-HAD and HHAR records."""

import argparse
import csv
import gzip
import json
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.stats import hypergeom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "revision6"))
from horizon import calibrated_brackets, crossing_probability
from sequential import rank_brackets, reference_rank


METHODS = ("HG", "sum", "JRC")
HEADER = ("dataset", "method", "runs", "saved_pct", "low_pct", "excess_pct")
ALPHA, RISK = 0.10, 0.05


def query_order(groups, n, seed, rep, fold, draw):
    """Repeat the released participant quotas, sample and permutation."""
    rng = np.random.default_rng(seed + rep * 10000 + fold * 100 + draw)
    participants = rng.permutation(np.unique(groups))
    quota, rem = divmod(n, len(participants))
    pool = np.concatenate([
        rng.permutation(np.flatnonzero(groups == u))[:quota + (i < rem)]
        for i, u in enumerate(participants)
    ])
    assert len(pool) == n
    return rng.permutation(pool)


@lru_cache(None)
def boundaries(n):
    """Use the same tail parameterization for Bonferroni, summed tails and JRC."""
    k = reference_rank(n, ALPHA)
    times = tuple(range(20, n, 20)) + (n,)
    t = np.asarray(times[:-1])
    hg = rank_brackets(n, times, RISK, ALPHA)
    jrc, audit = calibrated_brackets(n, times, RISK, ALPHA)

    def design(eta):
        lower = hypergeom.ppf(eta, n, k, t).astype(int)
        upper = hypergeom.ppf(1 - eta, n, k - 1, t).astype(int) + 1
        left = hypergeom.cdf(lower - 1, n, k, t)
        right = hypergeom.sf(upper - 1, n, k - 1, t)
        return tuple(zip(lower, upper)) + ((k, k),), float((left + right).sum())

    def crossing(pairs):
        lo = np.zeros(n + 1, dtype=np.int64)
        hi = np.arange(n + 1, dtype=np.int64) + 1
        lo[list(times)], hi[list(times)] = np.asarray(pairs).T
        return crossing_probability(n, k, lo, hi)

    bonferroni = RISK / (2 * len(t))
    assert design(bonferroni)[0] == hg
    assert design(audit["tail"])[0] == jrc

    # Keep the original bisection settings. Only the feasibility test changes.
    left, right = 1e-12, 0.5
    for _ in range(24):
        mid = (left + right) / 2
        if design(mid)[1] <= RISK - 1e-10:
            left = mid
        else:
            right = mid
    marginal, tail_sum = design(left)
    assert crossing(marginal) <= tail_sum + 1e-12 <= RISK
    assert abs(crossing(jrc) - audit["crossing"]) < 1e-10
    for (a, b), (c, d), (e, f) in zip(hg, marginal, jrc):
        assert a <= c <= e and b >= d >= f
    for name, eta in zip(METHODS, (bonferroni, left, audit["tail"])):
        pairs, total = design(eta)
        print(f"N={n} {name}: sum={total:.8f}, crossing={crossing(pairs):.8f}")
    return times, (hg, marginal, jrc)


def stop(observed, times, pairs, candidates, limit):
    """Use the sorted prefix and the running intersection at each check."""
    lo, hi = -np.inf, np.inf
    for t, (lower_rank, upper_rank) in zip(times, pairs):
        prefix = np.sort(observed[:t])
        a = -np.inf if lower_rank == 0 else prefix[lower_rank - 1]
        b = np.inf if upper_rank > t else prefix[upper_rank - 1]
        lo, hi = max(a, lo), min(b, hi)
        if lo > hi:
            lo, hi = a, b
        unresolved = candidates.searchsorted(hi, "right") - candidates.searchsorted(lo, "right")
        if unresolved <= limit:
            return t, hi
    raise AssertionError("The final check must be feasible")


def archived_runs(path, hhar):
    policies = ("HG", "JRC") if hhar else ("hypergeom", "horizon")
    rows = {}
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if row["score"] != "LAC" or row["policy"] not in policies:
                continue
            if hhar and int(row["N"]) != 240:
                continue
            if not hhar and float(row["tolerance"]) != 0.5:
                continue
            cap = int(row["N"] if hhar else row["ceiling"])
            key = cap, int(row["draw"]), policies.index(row["policy"])
            assert key not in rows, (path.name, key)
            rows[key] = row
    assert len(rows) == (80 if hhar else 320), path.name
    return rows


def collect(dataset):
    hhar = dataset == "hhar"
    folder = ROOT / ("confirmation_hhar" if hhar else "revision6")
    seed = json.loads((folder / "protocol.json").read_text(encoding="utf-8"))["query_seed_base"]
    paths = sorted((folder / "evaluation").glob(dataset + "_*_campaign.csv.gz"))
    if len(paths) != (45 if hhar else 105):
        sys.exit(f"Incomplete {dataset} evaluation records. Run python get_artifacts.py first.")
    totals = defaultdict(list)
    for path in paths:
        stem = path.name.removesuffix("_campaign.csv.gz")
        _, rep, fold, _ = stem.split("_")
        archived = archived_runs(path, hhar)
        with np.load(folder / "results" / "predictions" / (stem + ".npz")) as z:
            scores = (1 - z["cal_p"]).astype(float)
            groups = z["cal_g"]
            truth = scores[np.arange(len(scores)), z["cal_y"]]
            test = (1 - z["test_p"]).astype(float)
        candidates = np.sort(test.ravel())
        limit = len(test) // 2
        for n in ([240] if hhar else [120, 240, 480]):
            times, designs = boundaries(n)
            for draw in range(40):
                ids = query_order(groups, n, seed, int(rep), int(fold), draw)
                obs = truth[ids]
                results = [stop(obs, times, pairs, candidates, limit) for pairs in designs]
                # The complete cutoff enters only when scoring the three outputs.
                ref = np.sort(obs)[reference_rank(n, ALPHA) - 1]
                count = candidates.searchsorted(ref, "right")
                # USC-HAD has two planned ceilings that yield the same 480 windows.
                for cap in ([480, 960] if n == 480 else [n]):
                    for index, (t, hi) in enumerate(results):
                        extra = candidates.searchsorted(hi, "right") - count
                        if index in (0, 2):
                            row = archived[cap, draw, index // 2]
                            assert int(row["N"]) == n and int(row["queried"]) == t
                            if hhar:
                                assert abs(extra / len(test) - float(row["actual_inflation"])) < 1e-10
                            else:
                                assert ref == float(row["reference_q"]) and hi == float(row["upper"])
                        totals[METHODS[index]].append((1 - t / n, hi < ref, extra > limit))
    for method in METHODS:
        values = np.asarray(totals[method])
        assert len(values) == (1800 if hhar else 16800)
        assert not (values[:, 1] * values[:, 2]).any()
        yield [dataset, method, str(len(values)), *(f"{x:.8f}" for x in 100 * values.mean(0))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Optional new CSV file for the replayed rates")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to enable the consistency checks.")
    if args.out and args.out.exists():
        parser.error("Choose a new output file.")
    rows = [list(HEADER), *collect("uschad"), *collect("hhar")]
    with Path(__file__).with_suffix(".csv").open(encoding="utf-8", newline="") as f:
        expected = list(csv.reader(f))
    if rows != expected:
        sys.exit(f"Replay differs from the archived rates.\nObserved: {rows}")
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)
    print("Verified all six rows for 16,800 USC-HAD and 1,800 HHAR paired records.")


if __name__ == "__main__":
    main()
