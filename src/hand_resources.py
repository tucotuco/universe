"""Pure helpers for represented hand availability in native Actions.

Availability is derived from authored body-part slots and persisted Being state.
This module deliberately does not infer a grip-force law from dimensions or
weight; unusual Objects must author an explicit hand requirement.
"""

from collections.abc import Mapping

HAND_SLOTS = ("left hand", "right hand")
OBJECT_HANDS_REQUIRED_TAG = "universe.native_hands_required"


def unavailable_hands(states):
    """Return explicitly disabled hand names from a Being state mapping."""
    if not isinstance(states, Mapping):
        return frozenset()
    values = states.get("unavailable_body_parts", ())
    if type(values) not in (tuple, list, set, frozenset):
        return frozenset()
    return frozenset(value for value in values if type(value) is str)


def functional_hands(body_parts, states=None):
    """Represented hand slots usable for physical manipulation."""
    if not isinstance(body_parts, Mapping):
        return ()
    unavailable = unavailable_hands(states or {})
    return tuple(hand for hand in HAND_SLOTS
                 if hand in body_parts and hand not in unavailable)


def available_hands(body_parts, states=None, reserved=()):
    """Functional, empty hand slots not reserved by another Action."""
    if not isinstance(body_parts, Mapping):
        return ()
    reserved = set(reserved)
    return tuple(hand for hand in functional_hands(body_parts, states)
                 if body_parts.get(hand) is None and hand not in reserved)


def hands_required(tags):
    """Read an explicit one/two-hand authored Object requirement.

    Missing data defaults to one hand for the bounded generated-Arena catalog.
    Malformed or out-of-range declarations fail closed.
    """
    if not isinstance(tags, Mapping):
        return None
    value = tags.get(OBJECT_HANDS_REQUIRED_TAG, 1)
    return value if type(value) is int and value in (1, 2) else None


def pickup_hands_required(category, actor_size, object_size, tags):
    """Choose a conservative authored grip count for generated-Arena pickup.

    Weapon size follows the adopted one-size-larger/two-hand convention. Other
    Objects use an explicit one/two-hand tag; absent size/strength data is not
    converted into an invented force threshold.
    """
    explicit = hands_required(tags)
    if explicit is None:
        return None
    if category == "weapon" and actor_size is not None and object_size is not None:
        order = ("D", "T", "S", "M", "L", "H", "G", "C")
        if actor_size not in order or object_size not in order:
            return None
        delta = order.index(object_size) - order.index(actor_size)
        if delta > 1:
            return None
        if delta == 1:
            return 2
    return explicit
