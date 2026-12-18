"""Compare two versions of an agent on the same scenarios, one pair at a time."""

from dataclasses import dataclass, field

from traceverdict.replay import Trace


@dataclass
class Comparison:
    """Scenario names, sorted by what changed from the base to the candidate."""

    fixed: list[str] = field(default_factory=list)
    regressed: list[str] = field(default_factory=list)
    both_passed: list[str] = field(default_factory=list)
    both_failed: list[str] = field(default_factory=list)
    unstable: list[str] = field(default_factory=list)
    unpaired: list[str] = field(default_factory=list)


def compare(
    base: dict[str, list[Trace]], candidate: dict[str, list[Trace]]
) -> Comparison:
    """Pair judged runs; a scenario judged on one side only proves nothing.

    Each side of a scenario passed always, never, or sometimes. A candidate that
    fails even once where the base always passed has regressed; passing only
    sometimes where the base never passed is not a fix.
    """
    base = {name: runs for name, runs in base.items() if runs}
    candidate = {name: runs for name, runs in candidate.items() if runs}
    if not base.keys() & candidate.keys():
        raise ValueError("the two versions have no scenario in common")

    result = Comparison(unpaired=sorted(base.keys() ^ candidate.keys()))
    for name in sorted(base.keys() & candidate.keys()):
        before, after = base[name], candidate[name]
        # A scenario edited between the runs would be compared with itself in name only.
        if any(trace.scenario != before[0].scenario for trace in before + after):
            raise ValueError(f"{name}: the versions ran different scenarios")
        old = [not trace.violations for trace in before]
        new = [not trace.violations for trace in after]
        if all(old) and all(new):
            result.both_passed.append(name)
        elif all(old):
            result.regressed.append(name)
        elif not any(old) and all(new):
            result.fixed.append(name)
        elif not any(old) and not any(new):
            result.both_failed.append(name)
        else:
            result.unstable.append(
                f"{name} {sum(old)}/{len(old)} -> {sum(new)}/{len(new)}"
            )
    return result


def describe(comparison: Comparison) -> str:
    return "\n".join(
        f"  {group.replace('_', ' ')}: {len(names)}"
        + (f" ({', '.join(names)})" if names else "")
        for group, names in vars(comparison).items()
    )
