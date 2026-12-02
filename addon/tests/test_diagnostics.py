"""Persistent diagnostics retain useful locations without runtime secrets."""
import json
import logging

from petkit_local.main.diagnostics import PersistentDiagnostics
from petkit_local.web.api.logs import _read_service_diagnostics


def test_diagnostics_survive_restart_and_do_not_store_runtime_values(tmp_path):
    logger = logging.getLogger('petkit_local.test_diagnostics')
    logger.setLevel(logging.INFO)
    handler = PersistentDiagnostics(str(tmp_path))
    logger.addHandler(handler)
    try:
        logger.warning('Device failed: %s', 'sensitive-device-secret')
        try:
            raise ValueError('sensitive-exception-secret')
        except ValueError:
            logger.exception('Could not process device')
        handler._queue.join()
    finally:
        logger.removeHandler(handler)
        handler.close()
    raw = (tmp_path / 'diagnostics' / 'service.jsonl').read_text()
    assert 'sensitive-device-secret' not in raw
    assert 'sensitive-exception-secret' not in raw
    rows = [json.loads(line) for line in raw.splitlines()]
    assert [r['level'] for r in rows] == ['WARNING', 'ERROR']
    assert rows[0]['template'] == 'Device failed: %s'
    assert rows[1]['exception_type'] == 'ValueError'
    assert len(_read_service_diagnostics(str(tmp_path), 10)) == 2
    reopened = PersistentDiagnostics(str(tmp_path))
    reopened.close()
    assert len(_read_service_diagnostics(str(tmp_path), 10)) == 2
