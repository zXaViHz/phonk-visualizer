from pathlib import Path
import shutil
import threading
import unittest
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient

from config import ROOT
from web_server import create_app
from web_resources import Resources
from web_store import write_json


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.root = ROOT / '.validation' / ('resources-' + uuid.uuid4().hex)
        self.app = create_app(self.root)
        # No lifespan: never start workers or touch real resources.
        self.client = TestClient(self.app)
        self.store = self.app.state.store
        self.manager = self.app.state.manager
        self.resources = Resources(self.manager)
        self.image, self.audio, self.job = 'a' * 32, 'b' * 32, 'c' * 32
        for identifier, kind, extension in [(self.image, 'image', '.png'), (self.audio, 'audio', '.wav')]:
            (self.store.uploads / (identifier + extension)).write_bytes(b'fixture')
            write_json(self.store.uploads / (identifier + '.json'),
                       {'id': identifier, 'kind': kind, 'stored': identifier + extension, 'name': 'Tên riêng' + extension})
        self.path = self.store.jobs / self.job
        self.path.mkdir()
        write_json(self.path / 'request.json', {'id': self.job, 'created': 1, 'mode': 'full',
                   'image_id': self.image, 'audio_ids': [self.audio], 'settings': {'video_name': 'Video riêng'}})
        self.status('completed')
        (self.path / 'video.mp4').write_bytes(b'video fixture')
        (self.path / 'work').mkdir()
        (self.path / 'work' / 'audio.flac').write_bytes(b'temporary')
        (self.store.subjects / (self.image + '.png')).write_bytes(b'subject')
        self.preview = 'd' * 32
        (self.store.previews / self.preview).mkdir()
        (self.store.previews / self.preview / 'temp_base_layout.png').write_bytes(b'preview')

    def tearDown(self):
        self.client.close()
        shutil.rmtree(self.root)

    def status(self, status):
        write_json(self.path / 'state.json', {'status': status, 'stage': status, 'progress': 0})

    def delete(self, kind, identifier, **kwargs):
        return self.client.delete(f'/api/resources/{kind}/{identifier}?confirm=true', **kwargs)

    def test_inventory_names_sizes_and_all_groups(self):
        response = self.client.get('/api/resources')
        self.assertEqual(response.status_code, 200, response.text)
        items = response.json()['resources']
        self.assertEqual({item['kind'] for item in items}, {'job', 'upload', 'work', 'subject', 'preview'})
        video = next(item for item in items if item['kind'] == 'job')
        self.assertEqual(video['name'], 'Video riêng')
        self.assertEqual(video['bytes'], sum(path.stat().st_size for path in self.path.rglob('*') if path.is_file()))
        self.assertTrue(all(item['bytes'] > 0 for item in items))

    def test_confirmation_origin_and_invalid_identifiers(self):
        self.assertEqual(self.client.delete(f'/api/resources/job/{self.job}').status_code, 422)
        self.assertEqual(self.delete('job', self.job, headers={'Origin': 'https://example.com'}).status_code, 403)
        for identifier in ('bad', 'f' * 33, '%2E%2E%5Coutside'):
            self.assertEqual(self.delete('job', identifier).status_code, 422)
        self.assertTrue(self.path.exists())

    def test_all_active_resources_protected_and_process_terminal_race(self):
        for status in ('queued', 'running', 'unknown'):
            self.status(status)
            for kind, identifier in [('job', self.job), ('work', self.job), ('upload', self.image),
                                     ('upload', self.audio), ('subject', self.image), ('preview', self.preview)]:
                self.assertEqual(self.delete(kind, identifier).status_code, 409, (status, kind))
        self.status('completed')
        self.manager.processes[self.job] = object()
        self.assertEqual(self.delete('upload', self.image).status_code, 409)
        self.assertEqual(self.delete('work', self.job).status_code, 409)
        self.manager.processes.clear()

    def test_per_resource_deletion_preserves_unrelated_files(self):
        self.assertEqual(self.delete('work', self.job).status_code, 200)
        self.assertTrue((self.path / 'video.mp4').exists())
        self.assertEqual(self.delete('subject', self.image).status_code, 200)
        self.assertEqual(self.delete('preview', self.preview).status_code, 200)
        self.assertEqual(self.delete('job', self.job).status_code, 200)
        self.assertEqual(self.client.get('/api/jobs').json()['jobs'], [])
        self.assertEqual(self.delete('upload', self.image).status_code, 200)
        self.assertTrue(self.store.upload_path(self.audio).exists())
        self.assertEqual(self.delete('upload', self.image).status_code, 404)
        self.assertEqual(len(self.client.get('/api/resources').json()['resources']), 1)

    def test_cleanup_uses_one_inventory_and_skips_duplicate_work(self):
        for _ in range(30):
            path = self.store.previews / uuid.uuid4().hex
            path.mkdir()
            (path / 'layer.png').write_bytes(b'fixture')
        with patch.object(self.resources, 'inventory', wraps=self.resources.inventory) as inventory:
            result = self.resources.delete_all()
        inventory.assert_called_once()
        self.assertEqual(result['deleted'], 35)
        self.assertEqual(result['job_ids'], [self.job])
        self.assertEqual(self.resources.inventory(), [])

    def test_cleanup_keeps_running_job_and_inputs(self):
        self.status('running')
        response = self.client.post('/api/resources/cleanup?confirm=true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['deleted'], 0)
        self.assertTrue((self.path / 'work/audio.flac').is_file())
        self.assertTrue(self.store.upload_path(self.audio).is_file())

    def test_busy_preview_can_retry(self):
        with self.manager.lock:
            response = self.client.post('/api/preview', json={'image_id': self.image})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.client.get('/api/jobs').status_code, 200)

    def test_corrupt_job_fails_closed(self):
        (self.path / 'state.json').write_text('broken', encoding='utf-8')
        self.assertEqual(self.delete('upload', self.audio).status_code, 409)
        self.assertTrue(self.store.upload_path(self.audio).exists())

    def test_metadata_traversal_never_touches_outside_file(self):
        outside = self.root / 'outside.wav'
        outside.write_bytes(b'keep')
        metadata = self.store.upload(self.audio)
        for stored in ('../outside.wav', '..\\outside.wav', str(outside)):
            metadata['stored'] = stored
            write_json(self.store.uploads / (self.audio + '.json'), metadata)
            self.assertEqual(self.delete('upload', self.audio).status_code, 409)
            self.assertEqual(outside.read_bytes(), b'keep')

    def test_link_rejected_without_touching_target(self):
        target = self.root / 'outside'
        target.mkdir()
        (target / 'keep').write_bytes(b'keep')
        link = self.path / 'work' / 'link'
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest('Creating symlinks requires Windows Developer Mode/privilege')
        try:
            self.assertEqual(self.delete('job', self.job).status_code, 409)
            self.assertEqual((target / 'keep').read_bytes(), b'keep')
        finally:
            link.unlink()

    def test_failure_retains_history_and_reports_partial_progress(self):
        original = Path.unlink

        def fail(path, *args, **kwargs):
            if path.name == 'video.mp4':
                raise PermissionError('fixture locked')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'unlink', fail):
            response = self.delete('job', self.job)
        self.assertEqual(response.status_code, 409)
        self.assertIn('Chưa xóa hết', response.json()['detail'])
        self.assertTrue((self.path / 'request.json').exists())
        self.assertTrue((self.path / 'state.json').exists())
        self.assertEqual(self.delete('job', self.job).status_code, 200)

    def test_deleted_cancelled_queue_entry_does_not_kill_worker(self):
        self.status('cancelled')
        self.manager.pending.put(self.job)
        self.assertEqual(self.delete('job', self.job).status_code, 200)
        self.manager.pending.put(None)
        worker = threading.Thread(target=self.manager._loop)
        worker.start()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertFalse(self.path.exists())

    def test_create_and_delete_share_lock(self):
        entered, finished = threading.Event(), threading.Event()
        results = []

        def remove():
            entered.set()
            results.append(self.delete('upload', self.image).status_code)
            finished.set()

        with self.manager.lock:
            worker = threading.Thread(target=remove)
            worker.start()
            self.assertTrue(entered.wait(2))
            self.assertFalse(finished.wait(.1))
            # Simulate submission publishing a queued job before releasing its lock.
            self.status('queued')
        worker.join(timeout=3)
        self.assertEqual(results, [409])
        self.assertTrue(self.store.upload_path(self.image).exists())

    def test_junction_attribute_rejected(self):
        original = Path.lstat

        def junction(path, *args, **kwargs):
            value = original(path, *args, **kwargs)
            if path == self.path / 'work':
                class ReparseStat:
                    st_file_attributes = 0x400
                    st_mode = value.st_mode
                return ReparseStat()
            return value

        with patch.object(Path, 'lstat', junction):
            self.assertEqual(self.delete('work', self.job).status_code, 409)
        self.assertTrue((self.path / 'work' / 'audio.flac').exists())


if __name__ == '__main__':
    unittest.main()
