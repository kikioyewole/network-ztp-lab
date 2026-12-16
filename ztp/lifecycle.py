"""Lifecycle states and the rules for moving between them.

Pure logic: no NetBox, no network. The state machine asks this module
whether a move is legal before it writes anything.
"""

STATES = (
    "ready", "provisioning", "validating", "production",
    "maintenance", "unhealthy", "recovering", "failed",
)
STAGES = ("serial_check", "init_config", "os_check", "full_config")

# None means the device has no state yet.
TRANSITIONS = {
    None: {"ready"},
    "ready": {"provisioning"},
    "provisioning": {"validating", "failed"},
    "validating": {"production", "unhealthy"},
    "production": {"maintenance", "unhealthy", "ready"},
    "maintenance": {"validating", "unhealthy"},
    "unhealthy": {"recovering"},
    "recovering": {"validating", "failed"},
    "failed": {"ready"},
}

# Deliberate moves that must carry a stated reason (it goes in the audit log).
NEEDS_REASON = {
    ("production", "maintenance"),
    ("production", "ready"),
    ("failed", "ready"),
}


class TransitionError(Exception):
    """A requested state or stage change is not allowed."""


def check_transition(current, target, reason=None, stage=None):
    if current is not None and current not in STATES:
        raise TransitionError(f"unknown current state: {current}")
    if target not in STATES:
        raise TransitionError(f"unknown target state: {target}")
    allowed = TRANSITIONS[current]
    if target not in allowed:
        raise TransitionError(
            f"{current or 'no state'} -> {target} is not allowed "
            f"(allowed: {', '.join(sorted(allowed))})"
        )
    if (current, target) in NEEDS_REASON and not reason:
        raise TransitionError(f"{current} -> {target} needs a reason")
    if (current, target) == ("provisioning", "validating") and stage != "full_config":
        raise TransitionError(
            f"provisioning ends only after full_config (stage is {stage})"
        )


def first_stage():
    return STAGES[0]


def next_stage(stage):
    if stage not in STAGES:
        raise TransitionError(f"unknown stage: {stage}")
    index = STAGES.index(stage)
    if index == len(STAGES) - 1:
        raise TransitionError(f"{stage} is the last stage")
    return STAGES[index + 1]


MAX_MAINTENANCE_MINUTES = 24 * 60


def check_maintenance_minutes(minutes):
    valid = (isinstance(minutes, int) and not isinstance(minutes, bool)
             and 1 <= minutes <= MAX_MAINTENANCE_MINUTES)
    if not valid:
        raise TransitionError("maintenance needs an expected duration of "
                              f"1 to {MAX_MAINTENANCE_MINUTES} minutes")


def alerts_suppressed(state):
    """Health and drift jobs must skip a device while it is in Maintenance."""
    return state == "maintenance"


STAGE_MINUTES = 15  # a provisioning stage slower than this counts as stalled
