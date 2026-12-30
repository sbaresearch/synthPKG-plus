from evidence_ablation import mask
from evidence_audit import screen_batches
from journal.planning import admit_records


def admit(keep=True, month="2026-02", **change):
    meeting = dict(
        id="meeting",
        kind="meeting",
        start="2026-02-02T09:00",
        end="2026-02-02T10:00",
        contact="c1",
        text="Faculty meeting",
        place="online",
    )
    plan = dict(
        commitments=[meeting],
        opening_hours={},
        end="2026-03-31",
        contacts={"c1": [], "c2": []},
    )
    msg = dict(
        id="mail",
        kind="message",
        text="Invitation",
        about="meeting",
        start="2026-01-30T16:00",
        contact="c1",
    )
    msg.update(change)
    rejected = []
    rows = admit_records(
        [meeting], [msg], plan, "message", month, rejected, allow_advance=keep
    )
    assert bool(rejected) != bool(rows)
    return rows


def test_admit_earlier_linked_invitation_only():
    assert not admit(keep=False)
    assert admit()[0]["id"] == "m02_mail"
    assert admit()[0]["start"] == "2026-01-30T16:00"
    assert admit(start="2026-02-01T10:00")
    assert admit(start="2026-01-01T00:00")
    for change in (
        dict(contact="c2"),
        dict(about="other"),
        dict(month="2026-03"),
        dict(start="2025-12-31T23:59"),
        dict(start="2026-03-01T09:00"),
        dict(start="invalid"),
        dict(kind="purchase"),
        dict(start=None),
    ):
        assert not admit(**change)


def test_evidence_masks_at_each_step():
    topic = {"raw-meet": "Weekly"}
    row = dict(
        id="raw-mail",
        activity={"id": "raw-meet", "topic": "Presentation", "place": "online"},
        text="Hello",
        issue=dict(id="raw-mail", activity="raw-meet", quote="Hello", reason="test"),
        replacement="Hi",
    )
    a, b, c = [mask(row, x, "1", topic) for x in "ABC"]
    assert a["activity"] == dict(id="a1")
    assert b["activity"] == dict(id="a1", topic="Presentation", place="online")
    assert c["activity"] == dict(**b["activity"], planned_topic="Weekly")
    assert "raw-" not in str([a, b, c])
    assert dict(a, activity=b["activity"]) == b and dict(b, activity=c["activity"]) == c


def test_no_two_versions_of_message_in_same_screen():
    variants = {
        str(i): ({"cohort": "m", "history": "h", "id": i % 4}, i) for i in range(24)
    }
    batches = list(screen_batches(variants))
    assert sorted(x for b in batches for x in b.values()) == sorted(variants)
    for b in batches:
        assert len({variants[x][0]["id"] for x in b.values()}) == len(b)
