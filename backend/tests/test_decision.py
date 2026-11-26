from app.decision import Verdict, decide

BASE=dict(candidate='abc',validation_candidate='abc',review_candidate='abc',exit_codes=[0],findings=[],review_verdict='pass',iteration=1,max_iterations=2)

def check(**changes):
    return decide(**(BASE | changes)).verdict

def test_pass_and_stale_evidence():
    assert check()==Verdict.PASS
    assert check(review_candidate='old')==Verdict.BLOCKED
    assert check(exit_codes=[])==Verdict.BLOCKED

def test_environment_is_not_code_repair():
    finding={'category':'sandbox','severity':'medium','detail':'reviewer cannot write temp'}
    assert check(findings=[finding])==Verdict.PASS
    assert check(findings=[finding],exit_codes=[1])==Verdict.BLOCKED
    assert check(findings=[finding],review_verdict='fail')==Verdict.BLOCKED

def test_actionable_finding_and_limits():
    finding={'category':'code','severity':'high','detail':'wrong arithmetic'}
    assert check(findings=[finding])==Verdict.REPAIR_REQUIRED
    assert check(findings=[finding],iteration=2)==Verdict.FAILED
    assert check(findings=[finding],previous_candidate='abc')==Verdict.FAILED
    assert check(findings=[finding],previous_findings={'wrong arithmetic'})==Verdict.FAILED
    assert check(findings=[{'category':'security','severity':'critical','detail':'secret leak'}])==Verdict.SECURITY_REVIEW_REQUIRED

def test_control_states():
    assert check(approved=False)==Verdict.HUMAN_APPROVAL_REQUIRED
    assert check(provider_state='usage_limit')==Verdict.WAITING_FOR_USAGE_LIMIT
    assert check(provider_state='authentication_required')==Verdict.BLOCKED
    assert check(cancelled=True)==Verdict.CANCELLED


def test_candidate_snapshot_includes_untracked_changes(tmp_path):
    from app.main import candidate_snapshot
    (tmp_path / 'tracked.py').write_text('x = 1\n')
    first = candidate_snapshot(tmp_path)
    (tmp_path / 'untracked.py').write_text('y = 2\n')
    second = candidate_snapshot(tmp_path)
    assert first != second
    (tmp_path / 'untracked.py').write_text('y = 3\n')
    assert candidate_snapshot(tmp_path) != second


def test_planner_pytest_command_is_safe():
    from app.main import validate_command
    assert validate_command('python -m pytest -q test_mathbox.py') == ['python', '-m', 'pytest', '-q', 'test_mathbox.py']


def test_real_developer_fails_closed_on_unverified_workspace_boundary(tmp_path):
    import pytest
    from app.ai_execution import CodexFailure, run_codex
    with pytest.raises(CodexFailure, match='native sandbox commands can read unrelated') as exc:
        run_codex(cwd=tmp_path, prompt='test', role='codex_developer', data_dir=tmp_path,
                  emit=lambda *_: None)
    assert exc.value.category == 'isolation_unavailable'
