"""Which hospital to recommend, and the one-line reason. Code and thresholds only."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Option:
    id: str
    eta_s: float
    beds_share: float
    icu_share: float | None  # None when the hospital has no ICU beds
    suitable: bool  # its kind takes this sort of patient
    surge: bool  # predicted to fill from rerouted demand
    closure: str | None  # a closure the usual dry-weather road to it runs into


def has_room(option: Option, config: dict) -> bool:
    icu_ok = option.icu_share is None or option.icu_share < config["icu_threshold"]
    return icu_ok and option.beds_share < config["bed_threshold"] and not option.surge


def recommend(options: list[Option], config: dict) -> tuple[str | None, str]:
    if not options:
        return None, "No hospital can be reached by road"
    suitable = [o for o in options if o.suitable] or options
    roomy = [o for o in suitable if has_room(o, config)]
    chosen = min(roomy or suitable, key=lambda o: (o.eta_s, o.id))
    if roomy:
        reason = f"Lowest ETA among hospitals under {config['icu_threshold']:.0%} ICU"
        if any(o.surge and o.eta_s < chosen.eta_s for o in suitable):
            reason += ", passing over a nearer one predicted to fill"
    else:
        reason = "Lowest ETA; every suitable hospital is near capacity"
    if chosen.closure:
        reason += f", route avoids the {chosen.closure} closure"
    return chosen.id, reason
