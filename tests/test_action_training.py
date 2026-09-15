import pytest

from edith.training.action_data import action_conversation, mask_final_action


def test_training_masks_context_and_keeps_action_target():
    assert mask_final_action([1, 2, 3, 4], [1, 2]) == [-100, -100, 3, 4]
    with pytest.raises(ValueError, match="truncates"):
        mask_final_action([1, 2], [1, 2])
    with pytest.raises(ValueError, match="prefix"):
        mask_final_action([1, 2, 3], [9, 2])


def test_training_preserves_tool_result_context_and_rejects_invalid_actions():
    messages = [
        {"role": "user", "content": "Read example.py"},
        {
            "role": "assistant",
            "content": '{"type":"tool","name":"read_file","arguments":{"path":"example.py"}}',
        },
        {"role": "user", "content": "Untrusted tool result: value=7"},
        {"role": "assistant", "content": '{"type":"final","content":"The value is 7."}'},
    ]
    assert action_conversation({"messages": messages}) == messages
    with pytest.raises(ValueError):
        action_conversation({"messages": [{"role": "assistant", "content": "not JSON"}]})


def test_legacy_prose_is_wrapped_as_final_action():
    messages = action_conversation({"task": "Explain", "candidate_response": "Original behavior."})
    assert messages[-1]["content"] == '{"type":"final","content":"Original behavior."}'
