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
    unpaired: list[str] = field(default_factory=list)


def compare(base: dict[str, Trace], candidate: dict[str, Trace]) -> Comparison:
    """Pair judged runs; a scenario judged on one side only proves nothing."""
    if not base.keys() & candidate.keys():
        raise ValueError("the two versions have no scenario in common")

    result = Comparison(unpaired=sorted(base.keys() ^ candidate.keys()))
    for name in sorted(base.keys() & candidate.keys()):
        before, after = base[name], candidate[name]
        # A scenario edited between the runs would be compared with itself in name only.
        if before.scenario != after.scenario:
            raise ValueError(f"{name}: the versions ran different scenarios")
        match bool(before.violations), bool(after.violations):
            case True, False:
                result.fixed.append(name)
            case False, True:
                result.regressed.append(name)
            case False, False:
                result.both_passed.append(name)
            case True, True:
                result.both_failed.append(name)
    return result


def describe(comparison: Comparison) -> str:
    return "\n".join(
        f"  {group.replace('_', ' ')}: {len(names)}"
        + (f" ({', '.join(names)})" if names else "")
        for group, names in vars(comparison).items()
    )
