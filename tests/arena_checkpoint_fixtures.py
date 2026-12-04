"""Isolated pre-activation Arena fixtures for bounded Run/Spot checkpoint tests."""

from unittest.mock import patch


def generate_unstarted_checkpoint_arena(session, payload):
    """Build the pristine native input those checkpoint tests specifically require.

    Production Arena Generate and Load activate immediately. The bounded
    checkpoint contract under test intentionally accepts only an unstarted
    Encounter; suppress only the production activation hook while constructing
    that test fixture, then let the tested movement path activate it normally.
    """
    from encounter import Encounter

    with patch.object(Encounter, "activate_arena_from_pristine_state",
                      return_value=False):
        return session.generate(payload)
