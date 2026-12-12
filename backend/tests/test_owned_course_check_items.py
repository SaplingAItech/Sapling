"""Spec §13 A172 — check items for a student's own typed course (the A23
owned-course exception), and re-filing a document moved between courses.

A typed course (services/custom_courses.py) is drafted from its OWNER's
course material in that course, from its private chunks, ownership confirmed
by a read that fails to "not owned"; every other course stays on shared
chunks. Only deletion withdraws such a source, staff never see its items, and
it drafts at most CHECK_ITEM_MAX_CONCEPTS_PER_OWNED_DOC concepts per upload.
"""
import asyncio
from unittest.mock import MagicMock, patch

import pytest

from learning.params import CHECK_ITEM_MAX_CONCEPTS_PER_OWNED_DOC
from services import check_item_service as svc
from services import custom_courses as cc
from services.encryption import encrypt_if_present

U = "u1"
OWN = "own-course"


def _doc(**over):
    return {
        "id": "doc-1", "user_id": U, "offering_id": "off-1",
        "shareability": "course_material", "shareability_confidence": 0.9,
        "extracted_text": encrypt_if_present("plain body"), **over,
    }


def _owned(course=OWN, owner=U):
    """`offering_courses` answering off-1 → (course, owner)."""
    return patch.object(svc, "offering_courses", return_value={"off-1": (course, owner)})


# ── the source rule ─────────────────────────────────────────────────────────


def test_the_owners_course_material_is_a_source_for_their_own_course(monkeypatch):
    monkeypatch.setattr(cc, "offering_courses", lambda ids: {"off-1": (OWN, U)})
    dv = MagicMock(return_value="private")
    with patch.object(svc, "decide_visibility", dv):
        assert svc._source_kind(_doc(), OWN) == svc.SOURCE_OWNED
        assert svc.document_is_item_source(_doc(), OWN) is True
    dv.assert_not_called()  # the owned branch is decided before the shared one


@pytest.mark.parametrize("shareability", ["completed_work", "personal_notes", None])
def test_completed_work_and_notes_never_qualify(monkeypatch, shareability):
    monkeypatch.setattr(cc, "offering_courses", lambda ids: {"off-1": (OWN, U)})
    assert svc._source_kind(_doc(shareability=shareability), OWN) is None


def test_a_blocked_share_screen_shuts_the_owned_branch(monkeypatch):
    monkeypatch.setattr(cc, "offering_courses", lambda ids: {"off-1": (OWN, U)})
    blocked = MagicMock(blocked=True)
    with patch.object(svc, "screen_from_stored", return_value=blocked):
        assert svc._source_kind(_doc(), OWN) is None


def test_a_course_mismatch_is_refused(monkeypatch):
    """The document is in the owner's typed course, but the run drafts for
    another course: the shared path decides, and a typed course is private."""
    monkeypatch.setattr(cc, "offering_courses", lambda ids: {"off-1": (OWN, U)})
    monkeypatch.setattr(svc, "offering_is_owned", lambda off: True)
    monkeypatch.setattr("services.chunk_visibility.shares_class_context", lambda uid: True)
    assert svc._source_kind(_doc(), "some-other-course") is None


def test_someone_elses_typed_course_is_not_the_owned_branch(monkeypatch):
    monkeypatch.setattr(cc, "offering_courses", lambda ids: {"off-1": (OWN, "u2")})
    monkeypatch.setattr(svc, "offering_is_owned", lambda off: True)
    monkeypatch.setattr("services.chunk_visibility.shares_class_context", lambda uid: True)
    assert svc._source_kind(_doc(), OWN) is None


def test_a_catalog_course_is_never_drafted_from_private_chunks_even_when_the_owner_read_fails(monkeypatch):
    def boom(ids):
        raise RuntimeError("down")

    monkeypatch.setattr(cc, "offering_courses", boom)
    assert cc.owner_confirmed_course("off-1", U) is None  # fails to "not owned"
    monkeypatch.setattr("services.chunk_visibility.shares_class_context", lambda uid: True)
    monkeypatch.setattr(svc, "offering_is_owned", lambda off: False)
    rows = [
        {"id": "c1", "chunk_index": 0, "chunk_text": None, "visibility": "shared", "doc_id": "doc-1"},
        {"id": "c2", "chunk_index": 1, "chunk_text": None, "visibility": "private", "doc_id": "doc-1"},
    ]
    monkeypatch.setattr(svc, "chunks_for_document", lambda d: [dict(r) for r in rows])
    assert [c["id"] for c in svc.source_chunks(_doc(), "catalog-course")] == ["c1"]


def test_an_owned_source_gives_its_private_chunks_only(monkeypatch):
    monkeypatch.setattr(cc, "offering_courses", lambda ids: {"off-1": (OWN, U)})
    rows = [
        {"id": "c1", "chunk_index": 0, "chunk_text": None, "visibility": "shared", "doc_id": "doc-1"},
        {"id": "c2", "chunk_index": 1, "chunk_text": None, "visibility": "private", "doc_id": "doc-1"},
    ]
    monkeypatch.setattr(svc, "chunks_for_document", lambda d: [dict(r) for r in rows])
    assert [c["id"] for c in svc.source_chunks(_doc(), OWN)] == ["c2"]


def test_an_owned_upload_drafts_at_most_five_concepts(monkeypatch):
    docs = MagicMock()
    docs.select.return_value = [_doc()]
    monkeypatch.setattr(svc, "table", lambda name: docs)
    monkeypatch.setattr(svc, "source_material", lambda row, course_id=None: (svc.SOURCE_OWNED, [{"id": "c2"}]))
    seen = {}

    def concepts(**kw):
        seen.update(kw)
        return svc._NOTHING

    def combos(**kw):
        seen["combo_names"] = kw["concept_names"]
        return svc._NOTHING

    monkeypatch.setattr(svc, "generate_for_concepts", concepts)
    monkeypatch.setattr(svc, "generate_combos_for_document", combos)
    names = [f"Concept {n}" for n in range(9)] + ["concept 0"]
    svc._generate_for_document("doc-1", user_id=U, course_id=OWN, concept_names=names, flex=True)
    assert seen["max_concepts"] == CHECK_ITEM_MAX_CONCEPTS_PER_OWNED_DOC == 5
    assert seen["concept_names"] == names[:5] + ["concept 0"]
    assert seen["combo_names"] == seen["concept_names"]
    assert seen["user_id"] == U  # usage is the owner's


# ── withdrawal ──────────────────────────────────────────────────────────────


def _docs_table(rows):
    t = MagicMock()
    t.select.return_value = [dict(r) for r in rows]
    return t


def test_an_opt_out_withdraws_a_typed_course_document_for_every_other_course(monkeypatch):
    docs = _docs_table([
        {"id": "d-own", "user_id": U, "offering_id": "off-1"},
        {"id": "d-cat", "user_id": U, "offering_id": "off-cat"},
    ])
    monkeypatch.setattr(svc, "table", lambda name: docs)
    monkeypatch.setattr(svc, "_share_flags", lambda users: {U: False})  # opted out
    monkeypatch.setattr(svc, "offering_courses", lambda ids: {
        "off-1": (OWN, U), "off-cat": ("cat", None)})
    # d-gone is deleted: always withdrawn. d-own only stays a source for OWN.
    assert svc._withdrawn_sources(["d-own", "d-cat", "d-gone"], OWN) == ["d-cat", "d-gone"]
    assert svc._withdrawn_sources(["d-own", "d-cat", "d-gone"], "cs101") == ["d-cat", "d-gone", "d-own"]


def test_the_drafting_recheck_asks_for_the_course_being_drafted(monkeypatch):
    seen = []
    monkeypatch.setattr(svc, "_withdrawn_sources", lambda ids, course: seen.append(course) or [])
    assert svc._recheck_sources(["d"], user_id=U, document_id="d", course_id="cs101") == []
    assert seen == ["cs101"]


def test_an_opt_out_keeps_a_moved_documents_items_only_in_its_own_course(monkeypatch):
    """A document drafted CS101 items while shared, was then moved into the
    student's typed course: the opt-out retires its CS101 items and keeps
    the typed course's."""
    monkeypatch.setattr(svc, "page_all", lambda *a, **k: [
        {"id": "d-own", "offering_id": "off-1"}, {"id": "d-cat", "offering_id": "off-cat"}])
    monkeypatch.setattr(svc, "offering_courses", lambda ids: {
        "off-1": (OWN, U), "off-cat": ("cat", None)})
    retire = MagicMock(return_value=1)
    monkeypatch.setattr(svc, "retire_items_for_documents", retire)
    deletes = []
    items = MagicMock()
    items.delete.side_effect = lambda filters: deletes.append(filters) or [{"id": "x"}]
    monkeypatch.setattr(svc, "table", lambda name: items)
    assert svc.retire_items_for_uploader(U) == 2
    retire.assert_called_once_with(["d-cat"])
    assert deletes == [{"source_document_ids": 'ov.{"d-own"}', "course_id": f"neq.{OWN}", "select": "id"}]


def test_the_post_write_retirement_spares_only_the_own_course(monkeypatch):
    docs = _docs_table([{"id": "d-own", "user_id": U, "offering_id": "off-1"}])
    monkeypatch.setattr(svc, "table", lambda name: docs)
    monkeypatch.setattr(svc, "_share_flags", lambda users: {U: False})
    monkeypatch.setattr(svc, "offering_courses", lambda ids: {"off-1": (OWN, U)})
    own: dict = {}
    withdrawn = svc._withdrawn_sources(["d-own", "d-gone"], "cs101", own_out=own)
    assert withdrawn == ["d-gone", "d-own"] and own == {"d-own": OWN}
    retire = MagicMock(return_value=0)
    outside = MagicMock(return_value=3)
    monkeypatch.setattr(svc, "retire_items_for_documents", retire)
    monkeypatch.setattr(svc, "_retire_outside_course", outside)
    assert svc._retire_opted_out(withdrawn, own) == 3
    retire.assert_called_once_with(["d-gone"])
    outside.assert_called_once_with("d-own", OWN)


def test_an_unread_owner_answer_retires_everything_on_opt_out(monkeypatch):
    monkeypatch.setattr(svc, "page_all", lambda *a, **k: [{"id": "d-own", "offering_id": "off-1"}])

    def boom(ids):
        raise RuntimeError("down")

    monkeypatch.setattr(svc, "offering_courses", boom)
    retire = MagicMock(return_value=1)
    monkeypatch.setattr(svc, "retire_items_for_documents", retire)
    svc.retire_items_for_uploader(U)
    retire.assert_called_once_with(["d-own"])


# ── staff never see a typed course's items ─────────────────────────────────


def test_the_review_queue_and_course_reads_leave_typed_courses_out(monkeypatch):
    rows = [{"id": "i1", "course_id": "cat"}, {"id": "i2", "course_id": OWN}]
    monkeypatch.setattr(svc, "page_all", lambda *a, **k: [dict(r) for r in rows])
    monkeypatch.setattr(svc, "owned_course_ids", lambda ids: {c for c in ids if c == OWN})
    assert [r["id"] for r in svc.flagged_item_rows()] == ["i1"]
    assert svc.course_item_rows(OWN) == [] and svc.audit_population(OWN) == []
    assert svc.course_audit_rows(OWN) == []
    assert [r["id"] for r in svc.course_item_rows("cat")] == ["i1", "i2"]  # the fake ignores filters


def test_an_admin_action_on_a_typed_course_item_is_a_404(monkeypatch):
    from fastapi import HTTPException

    from routes import admin_check_items as route

    monkeypatch.setattr(route, "get_check_item", lambda i, include_held: MagicMock(course_id=OWN))
    monkeypatch.setattr(route, "staff_visible_course", lambda c: c != OWN)
    with pytest.raises(HTTPException) as err:
        route._stored("i2")
    assert err.value.status_code == 404


# ── account copy, wipe and backfills ───────────────────────────────────────


def test_the_account_copy_resets_drafting_on_owned_course_documents():
    from services import account_bundle

    catalog = {
        "courses": {"src-own": {"owned": True}, "src-cat": {"course_code": "CS 111"}},
        "offerings": {"o-own": {"course": "src-own"}, "o-cat": {"course": "src-cat"}},
    }
    docs = [
        {"id": "a", "offering_id": "t-own", "check_items_status": "done", "check_items_at": "x"},
        {"id": "b", "offering_id": "t-cat", "check_items_status": "done", "check_items_at": "x"},
    ]
    account_bundle._undrafted_in_owned_courses(docs, catalog, {"o-own": "t-own", "o-cat": "t-cat"})
    assert (docs[0]["check_items_status"], docs[0]["check_items_at"]) == (None, None)
    assert docs[1]["check_items_status"] == "done"


def test_the_wipe_deletes_a_typed_courses_loop_rows_with_it(monkeypatch):
    from services import account_wipe as aw

    deletes = []

    def table(name):
        t = MagicMock()
        t.delete.side_effect = lambda filters: deletes.append((name, filters)) or []
        return t

    monkeypatch.setattr(aw, "table", table)
    monkeypatch.setattr(aw, "page_all", lambda *a, **k: [{"id": OWN}, {"id": "kept"}])
    assert aw._delete_owned_courses(U, frozenset({"kept"})) == 1
    loop = [(n, f["course_id"]) for n, f in deletes if n != "courses"]
    assert loop == [(n, f"eq.{c}") for c in (OWN, "kept") for n in aw._COURSE_LOOP_TABLES]
    assert [f["id"] for n, f in deletes if n == "courses"] == [f"eq.{OWN}"]


def test_the_catalog_backfill_skips_typed_courses(monkeypatch, capsys):
    import scripts.backfill_check_items as backfill

    monkeypatch.setattr(backfill, "owned_course_ids", lambda ids: {OWN})
    args = MagicMock(course=None)
    monkeypatch.setattr(backfill, "page_all", lambda *a, **k: [{"course_id": "cat"}, {"course_id": OWN}])
    assert backfill._courses(args) == ["cat"]
    assert "skipped (A172)" in capsys.readouterr().out


def test_the_owned_backfill_requeues_done_uploads_with_no_items(monkeypatch):
    import scripts.backfill_owned_course_check_items as bf

    monkeypatch.setattr(bf, "_owned_courses", lambda: {OWN: U})
    monkeypatch.setattr(bf, "_offerings", lambda ids: {"off-1": OWN})
    monkeypatch.setattr(bf, "_done_documents", lambda offs: [
        {"id": "d1", "user_id": U, "offering_id": "off-1"},
        {"id": "d2", "user_id": U, "offering_id": "off-1"},
        {"id": "d3", "user_id": "u2", "offering_id": "off-1"},  # not the owner's
    ])
    monkeypatch.setattr(bf, "_has_items", lambda course, doc: doc == "d2")
    assert bf.plan() == ["d1"]


# ── re-filing a moved document ─────────────────────────────────────────────


class _Docs:
    """`documents` for update_document_row: one row, and who wrote what."""

    def __init__(self, before):
        self.before = before
        self.writes: list[tuple[str, dict]] = []

    def __call__(self, name):
        db = self

        class _T:
            async def aselect(self, *a, **k):
                return [dict(db.before)]

            async def aupdate(self, updates, filters):
                db.writes.append(("student", dict(updates)))
                return [{"id": "doc-1", **updates}]

        return _T()


def _move(monkeypatch, partitions: dict, before: dict, new_offering, *, withdraw=None):
    from services.documents import library

    docs = _Docs(before)
    calls = []
    monkeypatch.setattr(library, "table", docs)
    monkeypatch.setattr(library, "partition_for_offering", lambda off: partitions.get(off, (None, False)))

    async def write_move(doc, user, data):
        calls.append("write")
        docs.writes.append(("service", dict(data)))
        return [{"id": doc, **data}]

    monkeypatch.setattr(library, "_write_move", write_move)
    monkeypatch.setattr(library, "schedule_document_index", lambda doc, user: calls.append("index"))
    monkeypatch.setattr(library, "withdraw_moved_document_chunks",
                        withdraw or (lambda doc, user: calls.append("withdraw") or {}))
    asyncio.run(library.update_document_row("doc-1", U, {"offering_id": new_offering, "folder_id": None}))
    return calls, docs.writes


def test_moving_into_a_typed_course_withdraws_then_moves_and_reindexes_in_one_write(monkeypatch):
    calls, writes = _move(
        monkeypatch, {"off-cat": ("CAS CS 111", False), "off-own": (f"custom:{OWN}", True)},
        {"offering_id": "off-cat", "index_error": None}, "off-own")
    assert calls == ["withdraw", "write", "index"]
    [(who, data)] = writes
    assert who == "service" and data["offering_id"] == "off-own"
    assert data["index_status"] == "pending" and data["index_error"] is None
    assert data["check_items_status"] is None  # redrafted for the new course


def test_a_move_within_one_partition_keeps_the_chunks(monkeypatch):
    calls, writes = _move(monkeypatch, {"off-f": ("CAS CS 111", False), "off-s": ("CAS CS 111", False)},
                          {"offering_id": "off-f"}, "off-s")
    assert calls == ["write"]
    assert "index_status" not in writes[0][1] and writes[0][1]["check_items_status"] is None


def test_filing_a_no_course_document_makes_it_indexable(monkeypatch):
    calls, writes = _move(monkeypatch, {"off-1": ("CAS CS 111", False)},
                          {"offering_id": None, "index_error": "no_course"}, "off-1")
    assert calls == ["withdraw", "write", "index"]
    assert writes[0][1]["index_status"] == "pending"


def test_a_failed_withdrawal_writes_nothing_and_answers_unavailable(monkeypatch):
    from services.documents.errors import MoveUnavailable

    def boom(doc, user):
        raise RuntimeError("pg down")

    with pytest.raises(MoveUnavailable):
        _move(monkeypatch, {"off-cat": ("CAS CS 111", False), "off-own": (f"custom:{OWN}", True)},
              {"offering_id": "off-cat"}, "off-own", withdraw=boom)


def test_the_route_answers_a_failed_move_with_503(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app
    from routes import documents as route
    from services.documents.errors import MoveUnavailable

    async def owned(doc, user):
        return None

    async def filing(user, sent):
        return {"offering_id": "off-own"}

    async def fail(*a, **k):
        raise MoveUnavailable("Couldn't move this document right now. Please try again in a moment.")

    async def session(uid, request):
        return U

    monkeypatch.setattr(route, "_session_or_self", session)
    monkeypatch.setattr(route, "_require_owned_document", owned)
    monkeypatch.setattr(route.library_api, "resolve_filing", filing)
    monkeypatch.setattr(route, "update_document_row", fail)
    res = TestClient(app).patch("/api/documents/doc/doc-1", json={"user_id": U, "course_id": "c"})
    assert res.status_code == 503


def test_a_course_unchanged_patch_is_the_students_own_write(monkeypatch):
    calls, writes = _move(monkeypatch, {}, {"offering_id": "off-a"}, "off-a")
    assert calls == [] and writes[0][0] == "student"


# ── the moved document's chunks (chunk_visibility) ─────────────────────────


class _Chunks:
    """The four tables `_withdraw_document_chunks` reads and writes."""

    def __init__(self, rows):
        self.rows = {k: [dict(r) for r in v] for k, v in rows.items()}
        self.fail = False

    def __call__(self, name):
        db = self
        from tests.test_account_wipe import _match

        def hits(filters):
            return [r for r in db.rows.get(name, [])
                    if all(_match(r, k, v) for k, v in (filters or {}).items() if k != "select")]

        class _T:
            def select(self, columns="*", filters=None, **kw):
                if db.fail:
                    raise RuntimeError("pg down")
                return [dict(r) for r in hits(filters)]

            def select_with_count(self, columns="*", filters=None, order=None, limit=None, offset=0, **kw):
                rows = self.select(columns, filters)
                return rows[offset or 0:(offset or 0) + limit], len(rows)

            def delete(self, filters):
                gone = hits(filters)
                db.rows[name] = [r for r in db.rows.get(name, []) if r not in gone]
                if name == "course_chunks":
                    ids = {r["id"] for r in gone}
                    for led in ("course_chunk_sources", "course_chunk_contributors"):
                        db.rows[led] = [r for r in db.rows.get(led, []) if r["chunk_id"] not in ids]
                return gone

            def update(self, data, filters, **kw):
                for r in hits(filters):
                    r.update(data)
                return []

        return _T()


def test_a_moved_document_leaves_a_classmates_shared_chunk_and_stops_holding_it(monkeypatch):
    from services import chunk_visibility as cv

    db = _Chunks({
        "course_chunks": [
            {"id": "mine", "visibility": "shared", "category": "notes", "doc_id": "doc-1"},
            {"id": "both", "visibility": "shared", "category": "notes", "doc_id": "doc-1"},
        ],
        "course_chunk_sources": [
            {"chunk_id": "mine", "doc_id": "doc-1"},
            {"chunk_id": "both", "doc_id": "doc-1"},
            {"chunk_id": "both", "doc_id": "doc-2"},  # a classmate's upload
        ],
        "course_chunk_contributors": [
            {"chunk_id": "mine", "user_id": U},
            {"chunk_id": "both", "user_id": U},
            {"chunk_id": "both", "user_id": "u2"},
        ],
        "documents": [
            {"id": "doc-1", "user_id": U, "deleted_at": None},
            {"id": "doc-2", "user_id": "u2", "deleted_at": None},
        ],
        "user_settings": [],
    })
    monkeypatch.setattr(cv, "table", db)
    out = cv.withdraw_moved_document_chunks("doc-1", U)
    assert out["chunks_deleted"] == 1 and out["contributors_removed"] == 2
    assert [r["id"] for r in db.rows["course_chunks"]] == ["both"]
    assert db.rows["course_chunk_sources"] == [{"chunk_id": "both", "doc_id": "doc-2"}]
    assert db.rows["course_chunk_contributors"] == [{"chunk_id": "both", "user_id": "u2"}]
    assert db.rows["course_chunks"][0]["doc_id"] is None  # no longer names the moved doc
    # It holds nothing now: a second withdrawal finds nothing of its own.
    assert cv.withdraw_moved_document_chunks("doc-1", U)["considered"] == 0


def test_a_failing_moved_withdrawal_raises(monkeypatch):
    from services import chunk_visibility as cv

    db = _Chunks({})
    db.fail = True
    monkeypatch.setattr(cv, "table", db)
    with pytest.raises(RuntimeError):
        cv.withdraw_moved_document_chunks("doc-1", U)
