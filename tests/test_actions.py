from edith.agent.actions import FinalAction, parse_action


def test_plain_conversation_is_a_safe_final() -> None:
    action = parse_action("My name is EDITH.", allow_plain_final=True)
    assert isinstance(action, FinalAction)
    assert action.content == "My name is EDITH."


def test_invalid_json_object_still_rejected() -> None:
    try:
        parse_action('{"type":"tool"}')
    except ValueError:
        pass
    else:
        raise AssertionError("incomplete tool action must be rejected")
