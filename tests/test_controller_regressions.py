import asyncio
import json

import pytest

from edith.agent import Agent
from edith.contracts import TaskContract, TaskStatus
from edith.memory import MemoryStore
from edith.model import ModelError
from edith.tools import WorkspaceTools


class ScriptedModel:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.messages = []

    async def complete(self, messages):
        self.messages.append(json.loads(json.dumps(messages)))
        return next(self.outputs)


def tool(name, **arguments):
    return json.dumps({'type': 'tool', 'name': name, 'arguments': arguments})


def final(content='Done.'):
    return json.dumps({'type': 'final', 'content': content})


def make_agent(tmp_path, outputs, tools=None, max_steps=8):
    model = ScriptedModel(outputs)
    return Agent(
        model,
        tools or WorkspaceTools(tmp_path),
        MemoryStore(tmp_path / 'memory.db'),
        max_steps=max_steps,
    ), model


async def waiting_for_create(tmp_path):
    agent, model = make_agent(
        tmp_path, [tool('create_file', path='pending.txt', content='approved')]
    )
    contract = TaskContract(
        goal='Create pending.txt', approved_roots=[tmp_path],
        allowed_tools={'create_file'}, requires_confirmation={'create_file'},
    )
    result = await agent.start(contract.goal, contract=contract)
    token = agent.approve(result.task_id, result.pending_approval['call_id'])
    return agent, model, result, token


@pytest.mark.asyncio
async def test_cancel_revokes_pending_action_before_old_token_can_execute(tmp_path):
    agent, _, waiting, token = await waiting_for_create(tmp_path)

    cancelled = agent.cancel(waiting.task_id)

    assert cancelled.status == 'cancelled'
    assert cancelled.pending_approval is None
    with pytest.raises(ValueError, match='matching pending'):
        agent.approve(waiting.task_id, waiting.pending_approval['call_id'])
    with pytest.raises(ValueError, match='not waiting'):
        await agent.resume(waiting.task_id, token)
    assert not (tmp_path / 'pending.txt').exists()
    assert agent.status(waiting.task_id).tool_trace == ()


@pytest.mark.asyncio
@pytest.mark.parametrize('terminal', [TaskStatus.COMPLETED, TaskStatus.FAILED])
async def test_terminal_status_rejects_even_stale_pending_approval(tmp_path, terminal):
    agent, _, waiting, token = await waiting_for_create(tmp_path)
    # Simulate stale session approval metadata accompanying a terminal task state.
    agent.tasks.get(waiting.task_id).status = terminal

    with pytest.raises(ValueError, match='not waiting'):
        await agent.resume(waiting.task_id, token)
    with pytest.raises(ValueError, match='matching pending'):
        agent.approve(waiting.task_id, waiting.pending_approval['call_id'])
    assert not (tmp_path / 'pending.txt').exists()


@pytest.mark.asyncio
async def test_cancel_during_approved_tool_keeps_terminal_state_and_evidence(tmp_path):
    started, release = asyncio.Event(), asyncio.Event()

    class SlowTools(WorkspaceTools):
        async def execute(self, name, arguments):
            started.set()
            await release.wait()
            return await super().execute(name, arguments)

    agent, model = make_agent(
        tmp_path, [tool('read_file', path='answer.txt')], SlowTools(tmp_path)
    )
    (tmp_path / 'answer.txt').write_text('observed', encoding='utf-8')
    contract = TaskContract(
        goal='Read answer.txt', approved_roots=[tmp_path], allowed_tools={'read_file'},
        requires_confirmation={'read_file'},
    )
    waiting = await agent.start(contract.goal, contract=contract)
    token = agent.approve(waiting.task_id, waiting.pending_approval['call_id'])
    running = asyncio.create_task(agent.resume(waiting.task_id, token))
    await started.wait()
    agent.cancel(waiting.task_id)
    release.set()
    result = await running

    assert result.status == 'cancelled'
    assert result.pending_approval is None
    assert len(result.tool_trace) == 1
    assert 'observed' in result.tool_trace[0]['stdout']
    assert len(model.messages) == 1


@pytest.mark.asyncio
async def test_cancellation_wins_over_late_model_failure(tmp_path):
    started, release = asyncio.Event(), asyncio.Event()

    class DelayedFailure:
        async def complete(self, messages):
            started.set()
            await release.wait()
            raise ModelError('late model error')

    agent = Agent(DelayedFailure(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / 'memory.db'))
    running = asyncio.create_task(agent.start('Read the workspace'))
    await started.wait()
    task_id = next(iter(agent.sessions))
    agent.cancel(task_id)
    release.set()
    result = await running

    assert result.status == 'cancelled'
    assert result.content == 'Task cancelled by the user.'


@pytest.mark.asyncio
async def test_clarification_preserves_question_answer_and_conversation_history(tmp_path):
    question = 'Which file should I inspect?'
    agent, model = make_agent(tmp_path, [
        json.dumps({'type': 'clarify', 'question': question}), final('I will use worker.py.'),
    ])
    waiting = await agent.start('Help me inspect a file.', conversation_id='conversation')
    with pytest.raises(ValueError, match='contain a response'):
        await agent.provide_input(waiting.task_id, '  ')
    result = await agent.provide_input(waiting.task_id, 'worker.py')

    assert result.status == 'completed'
    assert model.messages[1][-2] == {
        'role': 'assistant',
        'content': json.dumps({'type': 'clarify', 'question': question}, separators=(',', ':')),
    }
    assert model.messages[1][-1] == {'role': 'user', 'content': 'worker.py'}
    assert 'worker.py' in agent.conversations['conversation'][0]['content']


@pytest.mark.asyncio
async def test_third_identical_failure_is_not_executed(tmp_path):
    repeated = tool('read_file', path='missing.txt')
    agent, model = make_agent(tmp_path, [repeated] * 3)
    result = await agent.start('Read missing.txt')

    assert result.status == 'failed'
    assert result.steps == 3
    assert len(result.tool_trace) == 2
    assert all(item['exit_code'] != 0 for item in result.tool_trace)
    assert 'failed twice' in result.content
    assert len(model.messages) == 3


@pytest.mark.asyncio
async def test_changed_arguments_can_recover_after_two_identical_failures(tmp_path):
    (tmp_path / 'real.txt').write_text('37', encoding='utf-8')
    repeated = tool('read_file', path='missing.txt')
    agent, _ = make_agent(
        tmp_path, [repeated, repeated, tool('read_file', path='real.txt'), final('37')]
    )
    result = await agent.start('Find the value')

    assert result.status == 'completed'
    assert result.tool_trace[-1]['exit_code'] == 0
    assert '37' in result.tool_trace[-1]['stdout']
    assert not any(item.startswith('Recovered after') for item in result.verification_evidence)


@pytest.mark.asyncio
@pytest.mark.parametrize('failed_tool', ['run_command', 'verify_changes'])
async def test_later_failed_verification_invalidates_prior_success(tmp_path, failed_tool):
    class VerificationTools(WorkspaceTools):
        async def run_command(self, program, args=None, cwd='.'):
            # Stable synthetic process exit codes; real workspace mutations/rereads remain used.
            return json.dumps({
                'exit_code': 1 if args == ['test_fails.py'] else 0, 'output': 'check output',
            })

    commands = [
        tool('create_file', path='updated.py', content='VALUE = 1\n'),
        tool('run_command', program='python', args=['test_passes.py']),
        tool('verify_changes', paths=['updated.py']),
        tool('run_command', program='python', args=['test_fails.py'])
        if failed_tool == 'run_command' else tool('verify_changes', paths=['missing.py']),
        final('Everything passed.'),
    ]
    agent, _ = make_agent(tmp_path, commands, VerificationTools(tmp_path), max_steps=5)
    result = await agent.start('Create and verify updated.py')

    assert result.status == 'budget_exhausted'
    assert result.content != 'Everything passed.'
    assert result.tool_trace[1]['verification_status'] == 'passed'
    assert result.tool_trace[2]['verification_status'] == 'passed'
    assert result.tool_trace[3]['exit_code'] != 0
    assert any('failed' in item for item in result.verification_evidence)


@pytest.mark.asyncio
async def test_cancelling_clarification_continuation_updates_task_state(tmp_path):
    started = asyncio.Event()

    class ClarificationModel:
        def __init__(self):
            self.calls = 0

        async def complete(self, messages):
            self.calls += 1
            if self.calls == 1:
                return json.dumps({'type': 'clarify', 'question': 'Which file?'})
            started.set()
            await asyncio.Event().wait()

    agent = Agent(
        ClarificationModel(), WorkspaceTools(tmp_path), MemoryStore(tmp_path / 'memory.db')
    )
    waiting = await agent.start('Read a file')
    running = asyncio.create_task(agent.provide_input(waiting.task_id, 'answer.txt'))
    await started.wait()
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running

    assert agent.status(waiting.task_id).status == 'cancelled'
    assert agent.status(waiting.task_id).pending_approval is None


@pytest.mark.asyncio
async def test_cancelling_resume_request_clears_pending_state(tmp_path):
    started = asyncio.Event()

    class WaitingTools(WorkspaceTools):
        async def execute(self, name, arguments):
            started.set()
            await asyncio.Event().wait()

    agent, _ = make_agent(
        tmp_path, [tool('create_file', path='new.txt', content='x')], WaitingTools(tmp_path)
    )
    contract = TaskContract(
        goal='Create new.txt', approved_roots=[tmp_path], allowed_tools={'create_file'},
        requires_confirmation={'create_file'},
    )
    waiting = await agent.start(contract.goal, contract=contract)
    token = agent.approve(waiting.task_id, waiting.pending_approval['call_id'])
    running = asyncio.create_task(agent.resume(waiting.task_id, token))
    await started.wait()
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running

    assert agent.status(waiting.task_id).status == 'cancelled'
    assert agent.status(waiting.task_id).pending_approval is None
    assert not (tmp_path / 'new.txt').exists()
