"""Fail closed when checkpoint / job correspondence cannot be proven."""

from netops.config import VERSION


class RecoveryRequired(RuntimeError):
    pass


def config(run_id):
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 200}


def pending(snapshot):
    interrupts = [i for task in snapshot.tasks for i in task.interrupts]
    if not interrupts:
        return None
    expected = snapshot.values.get("pending_observation")
    if (
        len(interrupts) != 1
        or not expected
        or interrupts[0].value != expected
        or snapshot.next != ("wait_human",)
    ):
        raise RecoveryRequired("Interrupt/pending checkpoint mismatch")
    return expected


def classify(job, snapshot, knowledge_version, pending_writes=None, expected_agent_version=VERSION):
    state = snapshot.values
    if not snapshot.values and not snapshot.next and getattr(snapshot, "created_at", None) is None:
        if job["kind"] == "START":
            return "start"
        raise RecoveryRequired("RESUME has no checkpoint")
    # An input checkpoint can precede initialize; its version fields are already in input.
    if (
        state.get("agent_version") != expected_agent_version
        or state.get("knowledge_version") != knowledge_version
    ):
        raise RecoveryRequired("Graph schema or knowledge version mismatch")
    if state.get("run_id") != job["run_id"]:
        raise RecoveryRequired("Checkpoint thread/run mismatch")
    if state.get("outcome") and not snapshot.next:
        return "publish"
    request = pending(snapshot)
    if job["kind"] == "START":
        return (
            "publish"
            if request
            else "continue"
            if snapshot.next
            else fail("START checkpoint has no next or outcome")
        )
    consumed = state.get("last_consumed_message_id") == job["input_message_id"]
    if consumed:
        if request and request["request_id"] == job["request_id"]:
            raise RecoveryRequired("Consumed feedback still matches unresolved interrupt")
        return (
            "publish"
            if request
            else "continue"
            if snapshot.next
            else fail("Consumed feedback without continuation")
        )
    if request and request["request_id"] == job["request_id"]:
        # A previous Command may be in checkpoint pending writes before wait_human returned.
        # Untested / interrupted resume delivery is deliberately held for manual reconciliation.
        if pending_writes and any(item[1] == "__resume__" for item in pending_writes):
            raise RecoveryRequired("Resume pending writes present without consumption checkpoint")
        if job.get("recovered", False):
            raise RecoveryRequired("Interrupted RESUME before consumption; inspect original job")
        return "resume"
    raise RecoveryRequired("Feedback does not match the latest interrupt or consumption marker")


def fail(message):
    raise RecoveryRequired(message)
