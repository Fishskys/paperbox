"""Deleting via REST must not destroy any external resource."""

import pytest
from fastapi import HTTPException

from app.api import papers
from app.services import cleanup_service, paper_service, search_pipeline
from tests.test_metadata_merge import make_paper


def test_delete_is_reversible(db_session, monkeypatch):
    paper = make_paper(db_session)
    db_session.commit()
    for method in ('app.search.opensearch.delete_by_paper_id', 'app.services.object_storage.delete_prefix',
                   'app.services.figure_service.invalidate_for_purge'):
        monkeypatch.setattr(method, lambda *_: pytest.fail('premature purge'))
    assert papers.delete_paper(paper.id, session=db_session).status_code == 204
    assert not paper_service.get_paper(db_session, paper.id)
    assert search_pipeline.trash_ids(db_session) == [paper.id]
    with pytest.raises(HTTPException) as error:
        papers.delete_paper(paper.id, session=db_session)
    assert error.value.status_code == 404
    cleanup_service.restore_paper(db_session, paper.id)
    assert search_pipeline.trash_ids(db_session) == []
    assert paper_service.get_paper(db_session, paper.id).status == 'INDEXED'
