# Requirements: old/new result naming compatibility and scoped private release uploads.
# Unknowns: real GitHub normalization and actual source format; mocks do not establish remote success.
# Risks: only replace scoped derivatives by deterministic names; no real remote requests in these tests.
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from fractions import Fraction
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import anime_benchmark as anime
import release_av1 as release


def asset(name, content=b'video', identity=1, label=None):
    return {'name': name, 'label': label, 'id': identity, 'size': len(content), 'state': 'uploaded',
            'digest': 'sha256:' + hashlib.sha256(content).hexdigest()}


class AnimeTests(unittest.TestCase):
    def test_legacy_bracket_and_normalized_label_selection(self):
        a, b = asset('clip.mp4.part001', identity=1), asset('clip.mp4.part002', identity=2)
        generated = 'clip[av1-svt-p6-t1-crf30-first1200].mp4'
        entries = [b, asset('av1-result-old.mp4'), asset(generated),
                   asset(generated + '.part001'), asset('clip.av1-svt-p6-t1-crf30-first1200.mp4', label=generated), a]
        self.assertEqual(release.source_assets(entries), ([a, b], True))
        self.assertEqual(release.source_assets(entries + [asset('another.mp4')], source_name='clip.mp4'), ([a, b], True))
        with self.assertRaises(ValueError):
            release.source_assets(entries + [asset('another.mp4')])
        with self.assertRaises(ValueError):
            release.source_assets([b], source_name='clip.mp4')

    def test_naming_scope_and_collision(self):
        name = anime.output_name('clip', 6, 1, 30, 1200)
        self.assertEqual(name, 'clip[av1-svt-p6-t1-crf30-first1200].mp4')
        self.assertEqual(anime.output_name('clip', 6, 1, 30, None), 'clip[av1-svt-p6-t1-crf30-full].mp4')
        allowed = anime.expected_names('clip', 1200)
        self.assertEqual(len(allowed), 14)
        self.assertIn(name, allowed)
        self.assertIn(name.removesuffix('.mp4') + '.evidence.json', allowed)
        names = allowed | {anime.asset_name(label) for label in allowed}
        for original in ('clip.mp4', 'clip.mp4.part001', 'clip.mp4.sha256', 'SHA256SUMS', 'av1-result-old.mp4'):
            self.assertNotIn(original, names)

    def test_source_config_and_credential_isolation(self):
        env = {'GH_TOKEN': 'read', 'GH_RELEASE_WRITE_TOKEN': 'write',
               'GITHUB_TOKEN': 'builtin', 'READ_TOKEN': 'read2', 'WRITE_TOKEN': 'write2', 'PATH': '/bin',
               'GITHUB_SHA': 'b' * 40, 'GITHUB_EVENT_NAME': 'push', 'GITHUB_RUN_ATTEMPT': '1',
               'GITHUB_EVENT_PATH': '/tmp/push.json'}
        event = {'before': anime.APPROVED_BEFORE, 'after': env['GITHUB_SHA'], 'ref': 'refs/heads/main'}
        with patch.dict(os.environ, env, clear=True), patch.object(anime, 'read_json', return_value=event):
            self.assertEqual(anime.child_env(), {k: env[k] for k in
                             ('PATH', 'GITHUB_SHA', 'GITHUB_EVENT_NAME', 'GITHUB_RUN_ATTEMPT', 'GITHUB_EVENT_PATH')})
            config, repo, tag = anime.source_config()
            self.assertEqual(config, anime.SOURCE)
            self.assertEqual((repo, tag), release.release_target(anime.SOURCE['release_url']))
        for wrong in ({'before': 'a' * 40}, {'after': 'c' * 40}, {'ref': 'refs/heads/other'}):
            with patch.dict(os.environ, env, clear=True), patch.object(anime, 'read_json', return_value={**event, **wrong}):
                with self.assertRaisesRegex(ValueError, 'not authorized'):
                    anime.source_config()
        for wrong in ({'GITHUB_RUN_ATTEMPT': '2'}, {'GITHUB_EVENT_NAME': 'workflow_dispatch'}):
            with patch.dict(os.environ, {**env, **wrong}, clear=True):
                with self.assertRaisesRegex(ValueError, 'not authorized'):
                    anime.source_config()

    def test_source_resolution_fixed_parts_and_private_scope(self):
        parts = [asset(f'clip.mp4.part{i:03}', bytes([i]), i) for i in range(1, 5)]
        config = {'source_name': 'clip.mp4', 'source_size': 4, 'release_id': 9,
                  'part_sha256': [release.digest(p) for p in parts]}
        def api(endpoint):
            if endpoint == 'repos/o/r':
                return {'visibility': 'private'}
            if '/tags/' in endpoint:
                return {'id': 9, 'immutable': False, 'draft': False}
            return [*reversed(parts), asset('clip[av1-svt-p6-t1-crf30-first12].mp4')]
        with patch.dict(os.environ, {'GH_TOKEN': 'read'}, clear=True), patch.object(release, 'api', side_effect=api):
            self.assertEqual(anime.resolve_source(config, 'o/r', 'v1')[2], parts)
            with self.assertRaisesRegex(ValueError, 'metadata changed'):
                anime.resolve_source({**config, 'part_sha256': ['a' * 64] * 4}, 'o/r', 'v1')
            with self.assertRaisesRegex(ValueError, 'size'):
                anime.resolve_source({**config, 'source_size': 5}, 'o/r', 'v1')
        with patch.dict(os.environ, {'GH_TOKEN': 'read'}, clear=True), patch.object(release, 'api', return_value={'visibility': 'public'}):
            with self.assertRaisesRegex(ValueError, 'not private'):
                anime.resolve_source(config, 'o/r', 'v1')

    def test_timestamp_preservation(self):
        log = 'config in time_base: 1/30000, frame_rate: 30000/1001\n' + '\n'.join(
            f'n: {i} pts: {i*1001} pts_time:{i/29.97} pos:0 fmt:yuv420p10le i:P iskey:{int(i==0)}'
            for i in range(5))
        self.assertEqual(anime.cadence(log, 5, Fraction(30000, 1001)), {'time_base': '1/30000', 'key_frames': 1})
        with self.assertRaisesRegex(ValueError, 'cadence'):
            anime.cadence(log.replace('pts: 2002', 'pts: 2004'), 5, Fraction(30000, 1001))
        with self.assertRaisesRegex(ValueError, 'Nonprogressive'):
            anime.cadence(log.replace('i:P', 'i:T'), 5, Fraction(30000, 1001))

    def test_format_preservation(self):
        s = {'width': 1280, 'height': 720, 'pix_fmt': 'yuv420p10le', 'r_frame_rate': '30000/1001',
             'sample_aspect_ratio': '1:1', 'color_range': 'tv'}
        o = {**s, 'codec_name': 'av1'}
        anime.compare_format(s, o)
        for k, v in [('width', 640), ('pix_fmt', 'yuv420p'), ('r_frame_rate', '30/1'), ('color_range', 'pc')]:
            with self.subTest(key=k), self.assertRaises(ValueError):
                anime.compare_format(s, {**o, k: v})

    def test_exact_upload_normalized_name_and_bracket_label(self):
        name = 'clip[av1-svt-p6-t1-crf30-first12].mp4'
        stored = 'clip.av1-svt-p6-t1-crf30-first12.mp4'
        uploaded = asset(stored, b'encoded', 99, name)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'GH_RELEASE_WRITE_TOKEN': 'write'}, clear=True):
            path = Path(tmp) / 'local.mp4'
            path.write_bytes(b'encoded')
            with patch.object(anime.http.client, 'HTTPSConnection') as http, \
                 patch.object(release, 'api', return_value=uploaded) as read, patch.object(release, 'gh') as write:
                response = http.return_value.getresponse.return_value
                response.status = 201
                response.read.return_value = json.dumps(uploaded).encode()
                result = anime.exact_upload('o/r', 9, path, name)
                self.assertEqual(result, {key: uploaded[key] for key in ('id', 'name', 'label', 'size', 'digest')})
                read.assert_called_once_with('repos/o/r/releases/assets/99')
                request = http.return_value.request.call_args
                self.assertIn('name=clip.av1-svt-p6-t1-crf30-first12.mp4', request.args[1])
                self.assertIn('label=clip%5Bav1-', request.args[1])
                self.assertNotIn('write', request.args[1])
                write.assert_not_called()

    def test_upload_stops_on_mismatch_and_conflict(self):
        name = 'clip[av1-svt-p6-t1-crf30-first12].mp4'
        uploaded = asset(anime.asset_name(name), b'encoded', 99, name)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'GH_RELEASE_WRITE_TOKEN': 'write'}, clear=True), \
             patch.object(anime.http.client, 'HTTPSConnection') as http, patch.object(release, 'api') as read, \
             patch.object(release, 'gh') as write:
            path = Path(tmp) / 'sample.mp4'
            path.write_bytes(b'encoded')
            response = http.return_value.getresponse.return_value
            response.status = 422
            response.read.return_value = b'{}'
            with self.assertRaisesRegex(ValueError, 'no overwrite'):
                anime.exact_upload('o/r', 9, path, name)
            read.assert_not_called()
            write.assert_not_called()
            response.status = 201
            response.read.return_value = json.dumps({**uploaded, 'digest': 'sha256:' + 'a'*64}).encode()
            with self.assertRaisesRegex(ValueError, 'size/digest'):
                anime.exact_upload('o/r', 9, path, name)
            response.read.return_value = json.dumps(uploaded).encode()
            read.return_value = {**uploaded, 'label': 'wrong'}
            with self.assertRaisesRegex(ValueError, 'Published asset verification'):
                anime.exact_upload('o/r', 9, path, name)
            write.assert_not_called()

    def test_scoped_replace_and_identical_reuse(self):
        name = anime.output_name('clip', 6, 1, 30, 12)
        allowed = anime.expected_names('clip', 12)
        old = asset(anime.asset_name(name), b'old', 99, name)
        staged = 'av1-result-stage-123-1-99.mp4'
        new = asset(staged, b'new', 100, staged)
        final = {**new, 'name': anime.asset_name(name), 'label': name}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new.mp4'
            path.write_bytes(b'new')
            with patch.object(anime, 'all_assets', return_value=[old, asset('clip.mp4.part001', identity=7),
                                                                asset('av1-result-old.mp4', identity=8)]), \
                 patch.object(anime, 'exact_upload', return_value=new) as upload, \
                 patch.object(release, 'api', side_effect=[old, new, final]), patch.object(release, 'gh') as write:
                self.assertEqual(anime.publish_asset('o/r', 9, path, name, allowed, '123', '1')['id'], 100)
                upload.assert_called_once_with('o/r', 9, path, staged)
                self.assertEqual([call.args[4:6] for call in write.call_args_list],
                                 [('DELETE', 'repos/o/r/releases/assets/99'), ('PATCH', 'repos/o/r/releases/assets/100')])
                self.assertTrue(all(call.kwargs['write'] for call in write.call_args_list))
                self.assertEqual(write.call_args.args[6:], ('-f', f'name={anime.asset_name(name)}', '-f', f'label={name}'))
            with patch.object(anime, 'all_assets', return_value=[final]), \
                 patch.object(anime, 'exact_upload') as upload, patch.object(release, 'gh') as write:
                self.assertEqual(anime.publish_asset('o/r', 9, path, name, allowed, '123', '1')['id'], 100)
                upload.assert_not_called()
                write.assert_not_called()

    def test_replacement_rejects_ambiguous_names_and_failed_upload(self):
        name = anime.output_name('clip', 6, 1, 30, 12)
        allowed = anime.expected_names('clip', 12)
        old = asset(anime.asset_name(name), b'old', 99, name)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new.mp4'
            path.write_bytes(b'new')
            for item in ({**old, 'name': name.upper()}, {**old, 'label': 'other'}):
                with self.subTest(item=item), patch.object(anime, 'all_assets', return_value=[item]), \
                     patch.object(anime, 'exact_upload') as upload, patch.object(release, 'gh') as write:
                    with self.assertRaisesRegex(ValueError, 'Ambiguous'):
                        anime.publish_asset('o/r', 9, path, name, allowed, '123', '1')
                    upload.assert_not_called()
                    write.assert_not_called()
            with patch.object(anime, 'all_assets', return_value=[old]), \
                 patch.object(anime, 'exact_upload', side_effect=RuntimeError('mock failure')), patch.object(release, 'gh') as write:
                with self.assertRaises(RuntimeError):
                    anime.publish_asset('o/r', 9, path, name, allowed, '123', '1')
                write.assert_not_called()
            with patch.object(anime, 'all_assets') as listing, patch.object(release, 'gh') as write:
                with self.assertRaisesRegex(ValueError, 'Unauthorized'):
                    anime.publish_asset('o/r', 9, path, 'clip.mp4.part001', allowed, '123', '1')
                listing.assert_not_called()
                write.assert_not_called()

    def test_replacement_aborts_on_changed_old_and_retains_staging_on_rename_error(self):
        name = anime.output_name('clip', 6, 1, 30, 12)
        allowed = anime.expected_names('clip', 12)
        old = asset(anime.asset_name(name), b'old', 99, name)
        staged = 'av1-result-stage-123-1-99.mp4'
        new = asset(staged, b'new', 100, staged)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new.mp4'
            path.write_bytes(b'new')
            with patch.object(anime, 'all_assets', return_value=[old]), \
                 patch.object(anime, 'exact_upload', return_value=new), \
                 patch.object(release, 'api', return_value={**old, 'size': 99}), patch.object(release, 'gh') as write:
                with self.assertRaisesRegex(ValueError, 'changed'):
                    anime.publish_asset('o/r', 9, path, name, allowed, '123', '1')
                write.assert_not_called()
            with patch.object(anime, 'all_assets', return_value=[old]), \
                 patch.object(anime, 'exact_upload', return_value=new), \
                 patch.object(release, 'api', side_effect=[old, new]), \
                 patch.object(release, 'gh', side_effect=[b'', RuntimeError('mock rename failure')]) as write:
                with self.assertRaisesRegex(ValueError, 'staging asset retained'):
                    anime.publish_asset('o/r', 9, path, name, allowed, '123', '1')
                self.assertEqual([call.args[4:6] for call in write.call_args_list],
                                 [('DELETE', 'repos/o/r/releases/assets/99'), ('PATCH', 'repos/o/r/releases/assets/100')])

    def test_raw_evidence_roundtrip_and_integrity(self):
        label = 'p6-t1-crf30'
        name = label + '.mp4'
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            files = ['source-probe.json', 'source-motion.txt', 'decode-source.mp4.log',
                     'decode-source.mp4.progress', 'decode-source.mp4.command.json',
                     f'probe-{name}.json', f'packets-{name}.json', f'metric-{name}.json',
                     f'psnr-{name}.txt', f'ssim-{name}.txt', f'enc-pre-{label}.txt',
                     f'enc-post-{label}.txt', f'mux-pre-{label}.txt']
            for phase in (f'encode-{label}', f'decode-{name}', f'metric-{name}'):
                files.extend(f'{phase}.{ext}' for ext in ('log', 'progress', 'command.json'))
            for index, file in enumerate(files):
                (work / file).write_bytes(b'raw\r\n\xff' if index == 0 else b'raw\r\n')
            raw = anime.evidence_files(work, label, name)
            self.assertEqual(set(raw), set(files))
            for file, record in raw.items():
                payload = record['content'].encode(record['encoding'])
                self.assertEqual(payload, (work / file).read_bytes())
                self.assertEqual(record['bytes'], len(payload))
                self.assertEqual(record['sha256'], hashlib.sha256(payload).hexdigest())

    def test_six_evidence_one_selected_sample_two_reports(self):
        config = {'source_name': 'clip.mp4', 'source_size': 20, 'release_id': 9}
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            report = {'source': {'release_id': 9, 'name': 'clip.mp4', 'bytes': 20,
                      'sha256': 'source-digest', 'actual_frames': 12}, 'run_id': '123', 'attempt': '1', 'cases': []}
            seen = []
            def send(repo, release_id, path, name):
                self.assertEqual((repo, release_id), ('o/r', 9))
                self.assertTrue(path.is_file())
                item = asset(anime.asset_name(name), path.read_bytes(), 100 + len(seen), name)
                if name.endswith('.evidence.json'):
                    evidence = anime.read_json(path)
                    self.assertEqual(evidence['raw'], {'private.log': 'raw'})
                    self.assertNotIn('asset', evidence['case'])
                    self.assertEqual(evidence['case']['output_identity']['digest'], asset('x', b'encoded')['digest'])
                seen.append(item)
                return {key: item[key] for key in ('id', 'name', 'label', 'size', 'digest')}
            with patch.object(anime, 'source_config', return_value=(config, 'o/r', 'v1')), \
                 patch.object(anime, 'resolve_source', return_value=({'id': 9}, [], [])), \
                 patch.object(anime, 'check_write_read'), patch.object(release, 'original_digest', return_value='source-digest'), \
                 patch.object(anime, 'all_assets', side_effect=lambda *_: list(seen)), \
                 patch.object(anime, 'exact_upload', side_effect=send), \
                 patch.object(anime, 'evidence_files', return_value={'private.log': 'raw'}), \
                 patch('sys.stdout', new=io.StringIO()):
                for p, t, c in anime.CASES:
                    local = f'p{p}-t{t}-crf{c}.mp4'
                    (work / local).write_bytes(b'encoded')
                    row = {'preset': p, 'tune': t, 'crf': c, 'local_name': local, 'frames': 12,
                           'packet_bytes': 7 if c == 36 and t == 1 else 9, 'vmaf': 95., 'vmaf_p5': 94., 'psnr_yuv_average': ['45'] * 4,
                           'ssim': .99, 'encode': {'seconds': 1.}}
                    anime.publish_case(work, report, row, config, 'o/r', 9)
                    report['cases'].append(row)
                self.assertEqual(len(seen), 6)
                anime.write_json(work / 'report.json', report)
                anime.publish(work)
            self.assertEqual(len(seen), 9)
            names = [item['name'] for item in seen]
            self.assertEqual(sum(n.endswith('.mp4') for n in names), 1)
            self.assertIn('clip.av1-svt-p6-t1-crf36-first12.mp4', names)
            self.assertEqual(sum(n.endswith('.evidence.json') for n in names), 6)
            self.assertEqual(sum(n.endswith('.report.json') or n.endswith('.report.md') for n in names), 2)
            self.assertNotIn('private.log', names)
            self.assertEqual(anime.read_json(work / 'report.json')['status'], 'complete')

    def test_per_case_upload_failure_preserves_prior_case(self):
        config = {'source_name': 'clip.mp4'}
        report = {'source': {'actual_frames': 12}, 'run_id': '123', 'attempt': '1', 'cases': []}
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            names = []
            def send(repo, release_id, path, name, *args):
                if 'crf36' in name:
                    raise RuntimeError('mock interrupted upload')
                names.append(name)
                return {'name': name}
            with patch.object(anime, 'publish_asset', side_effect=send), \
                 patch.object(anime, 'evidence_files', return_value={'data': 'raw'}), patch('sys.stdout', new=io.StringIO()):
                first = {'preset': 6, 'tune': 1, 'crf': 30, 'frames': 12, 'local_name': 'p6-t1-crf30.mp4'}
                (work / first['local_name']).write_bytes(b'encoded')
                anime.publish_case(work, report, first, config, 'o/r', 9)
                second = {'preset': 6, 'tune': 1, 'crf': 36, 'frames': 12,
                          'local_name': 'p6-t1-crf36.mp4'}
                (work / second['local_name']).write_bytes(b'encoded')
                with self.assertRaises(RuntimeError):
                    anime.publish_case(work, report, second, config, 'o/r', 9)
                self.assertEqual(len(names), 1)
                self.assertIn('evidence_asset', first)

    def test_winner_quality_floor_and_complete_matrix(self):
        rows = [{'preset': p, 'tune': t, 'crf': c, 'packet_bytes': 100 - i,
                 'vmaf': 95., 'vmaf_p5': 94., 'psnr_yuv_average': ['45'] * 4,
                 'ssim': .99, 'encode': {'seconds': 1.}}
                for i, (p, t, c) in enumerate(anime.CASES)]
        rows[2]['vmaf'] = 94.
        rows[3]['vmaf_p5'] = 93.
        rows[4]['psnr_yuv_average'][3] = '44'
        rows[5]['ssim'] = .98
        self.assertIs(anime.select_winner(rows), rows[1])
        self.assertEqual([r['winner_eligible'] for r in rows], [True, True, False, False, False, False])
        rows[1]['vmaf_p5'] = 93.
        self.assertIs(anime.select_winner(rows), rows[0])
        with self.assertRaisesRegex(ValueError, 'Six completed'):
            anime.select_winner(rows[:-1])


# F4-D1-F2 focused tests: synthetic bytes, no network or real Release operations.
class StageEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.label = 'p6-t1-crf30'
        self.local = self.label + '.mp4'
        (self.work / self.local).write_bytes(b'synthetic-video')
        self.config = {'source_name': 'clip.mp4'}
        self.report = {'source': {'actual_frames': 12}, 'run_id': '123', 'attempt': '1', 'cases': []}
        self.row = {'preset': 6, 'tune': 1, 'crf': 30, 'frames': 12, 'local_name': self.local}

    def test_stage_raw_excludes_missing_metrics(self):
        label, name = self.label, self.local
        names = ['source-probe.json', 'source-motion.txt', 'decode-source.mp4.log',
                 'decode-source.mp4.progress', 'decode-source.mp4.command.json',
                 f'probe-{name}.json', f'packets-{name}.json', f'enc-pre-{label}.txt',
                 f'enc-post-{label}.txt', f'mux-pre-{label}.txt']
        for phase in (f'encode-{label}', f'decode-{name}'):
            names.extend(f'{phase}.{ext}' for ext in ('log', 'progress', 'command.json'))
        for filename in names:
            (self.work / filename).write_bytes(b'raw\r\n\xff')
        raw = anime.evidence_files(self.work, label, name, complete=False)
        self.assertEqual(set(raw), set(names))
        self.assertEqual(len(raw), 16)
        self.assertTrue(all(record['content'].encode(record['encoding']) == b'raw\r\n\xff'
                            for record in raw.values()))
        with self.assertRaises(FileNotFoundError):
            anime.evidence_files(self.work, label, name)
        metrics = [f'metric-{name}.json', f'psnr-{name}.txt', f'ssim-{name}.txt']
        metrics.extend(f'metric-{name}.{ext}' for ext in ('log', 'progress', 'command.json'))
        for filename in metrics:
            (self.work / filename).write_bytes(b'metrics')
        self.assertEqual(len(anime.evidence_files(self.work, label, name)), 22)

    def test_same_name_stage_then_complete(self):
        sent = []
        def upload(repo, release_id, path, name, *args):
            sent.append((name, anime.read_json(path)))
            return {'id': len(sent), 'name': name}
        with patch.object(anime, 'evidence_files', side_effect=lambda *a, complete: {'complete': complete}), \
             patch.object(anime, 'publish_asset', side_effect=upload):
            anime.publish_case(self.work, self.report, self.row, self.config, 'o/r', 9, complete=False)
            self.assertEqual(self.row['evidence_status'], 'encoded_decoded')
            self.assertNotIn('vmaf', sent[0][1]['case'])
            self.row['vmaf'] = 95.
            anime.publish_case(self.work, self.report, self.row, self.config, 'o/r', 9)
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0][0], sent[1][0])
        self.assertTrue(sent[0][0].endswith('.evidence.json'))
        self.assertEqual([d['evidence_status'] for _, d in sent], ['encoded_decoded', 'complete'])
        self.assertEqual(sent[0][1]['case']['output_identity'], sent[1][1]['case']['output_identity'])
        self.assertNotIn('evidence_asset', sent[1][1]['case'])
        self.assertEqual(self.row['evidence_asset']['id'], 2)

    def test_output_change_prevents_complete_evidence(self):
        with patch.object(anime, 'evidence_files', return_value={}), \
             patch.object(anime, 'publish_asset', return_value={'id': 1}) as upload:
            anime.publish_case(self.work, self.report, self.row, self.config, 'o/r', 9, complete=False)
            (self.work / self.local).write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'Output changed'):
                anime.publish_case(self.work, self.report, self.row, self.config, 'o/r', 9)
            self.assertEqual(upload.call_count, 1)
            self.assertEqual(self.row['evidence_status'], 'encoded_decoded')

    def test_partial_cases_cannot_publish_winner(self):
        self.report['cases'] = [{'preset': p, 'tune': t, 'crf': c, 'evidence_status': 'encoded_decoded'}
                                for p, t, c in anime.CASES]
        anime.write_json(self.work / 'report.json', self.report)
        with patch.object(anime, 'publication_context', return_value=(self.config, 'o/r', {'id': 9})), \
             patch.object(anime, 'all_assets', return_value=[]), \
             patch.object(anime, 'publish_asset') as upload:
            with self.assertRaisesRegex(ValueError, 'Incomplete case evidence'):
                anime.publish(self.work)
            upload.assert_not_called()

    def test_benchmark_saves_stage_before_metric_error(self):
        source = {'width': 3840, 'height': 2160, 'pix_fmt': 'yuv420p', 'r_frame_rate': '60',
                  'field_order': 'progressive', 'codec_name': 'h264'}
        out = {**source, 'codec_name': 'av1'}
        anime.write_json(self.work / 'input.json', {'name': 'clip.mp4'})
        (self.work / 'build-info.txt').write_text('synthetic build')
        timings = {'seconds': 1., 'rss_kib': 1, 'frames': 3600, 'key_frames': 1}
        order = []
        def encode(*args):
            return ('preset / tune / pred struct : 6 / PSNR / random access\n'
                    'BRC mode / rate factor : CRF / 30.0 \n')
        def upload(repo, release_id, path, name, *args):
            order.append(('upload', name, anime.read_json(path)['evidence_status']))
            return {'id': 1, 'name': name}
        def fail_metric(*args):
            order.append(('metric',))
            raise RuntimeError('simulated evaluation interruption')
        env = {'GITHUB_RUN_ID': '123', 'GITHUB_RUN_ATTEMPT': '1', 'FFMPEG_PREFIX': str(self.work)}
        with patch.dict(os.environ, env, clear=True), \
             patch.object(anime, 'probe', side_effect=[source, out]), \
             patch.object(anime, 'decode', return_value=timings), \
             patch.object(anime, 'sample_motion', return_value={}), \
             patch.object(anime.subprocess, 'check_output', return_value=b'{}'), \
             patch.object(anime, 'publication_context', return_value=(self.config, 'o/r', {'id': 9})), \
             patch.object(anime, 'run_ffmpeg', side_effect=encode), \
             patch.object(anime, 'bench', return_value=timings), \
             patch.object(anime, 'encoding_statistics', return_value={}), \
             patch.object(anime, 'packet_stats', return_value={'packet_bytes': 10}), \
             patch.object(anime, 'evidence_files', return_value={}), \
             patch.object(anime, 'publish_asset', side_effect=upload), \
             patch.object(anime, 'metrics', side_effect=fail_metric):
            with self.assertRaisesRegex(RuntimeError, 'evaluation interruption'):
                anime.benchmark(self.work)
        self.assertEqual(order, [('upload', 'clip[av1-svt-p6-t1-crf30-first3600].evidence.json', 'encoded_decoded'), ('metric',)])
        self.assertFalse((self.work / 'report.json').exists())


# F4-D1-F3: observed normalization, exact mapping and safe replacement.
class NameCompatibilityTests(unittest.TestCase):
    def test_all_derivative_names_and_staging_are_deterministic(self):
        labels = anime.expected_names('clip', 3600)
        self.assertEqual(len(labels), 14)
        names = {anime.asset_name(label) for label in labels}
        self.assertEqual(len(names), 14)
        for label in labels:
            self.assertEqual(anime.asset_name(label), label.replace('[', '.').replace(']', ''))
        for ext in ('mp4', 'json', 'md'):
            name = f'av1-result-stage-123-1-99.{ext}'
            self.assertEqual(anime.asset_name(name), name)
        for name in ('clip.mp4.part001', '../clip[av1-svt-p6-t1-crf30-first12].mp4',
                     'clip[other].mp4', 'clip[av1-svt-p6-t1-crf30-first12].exe'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'Unsupported'):
                anime.asset_name(name)

    def test_existing_run17_metadata_reuses_exact_identity(self):
        label = anime.output_name('liuying-xjiaotuan', 6, 1, 30, 3600).removesuffix('.mp4') + '.evidence.json'
        old = {'id': 880476976, 'name': 'liuying-xjiaotuan.av1-svt-p6-t1-crf30-first3600.evidence.json',
               'label': label, 'state': 'uploaded', 'size': 3348059,
               'digest': 'sha256:' + 'a' * 64}  # Synthetic digest; no private evidence content in test.
        allowed = anime.expected_names('liuying-xjiaotuan', 3600)
        with patch.object(release, 'local_asset', return_value={'size': old['size'], 'digest': old['digest']}), \
             patch.object(anime, 'all_assets', return_value=[old]), \
             patch.object(anime, 'exact_upload') as upload, patch.object(release, 'gh') as write:
            result = anime.publish_asset('o/r', 9, Path('synthetic.json'), label, allowed, '123', '1')
            self.assertEqual(result['id'], 880476976)
            self.assertEqual(result['name'], old['name'])
            upload.assert_not_called()
            write.assert_not_called()

    def test_conflicting_name_or_label_stops_before_any_write(self):
        name = anime.output_name('clip', 6, 1, 30, 12)
        old = asset(anime.asset_name(name), b'old', 99, name)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new.mp4'
            path.write_bytes(b'new')
            for entries in ([{**old, 'label': ''}], [{**old, 'name': 'unexpected.mp4'}],
                            [{**old, 'name': anime.asset_name(name).upper()}],
                            [old, {**old, 'id': 100, 'name': 'different.mp4'}]):
                with self.subTest(entries=entries), patch.object(anime, 'all_assets', return_value=entries), \
                     patch.object(anime, 'exact_upload') as upload, patch.object(release, 'gh') as write:
                    with self.assertRaisesRegex(ValueError, 'Ambiguous'):
                        anime.publish_asset('o/r', 9, path, name, anime.expected_names('clip', 12), '123', '1')
                    upload.assert_not_called()
                    write.assert_not_called()

    def test_remote_name_label_digest_and_id_must_match(self):
        label = anime.output_name('clip', 6, 1, 30, 12)
        item = asset(anime.asset_name(label), b'video', 99, label)
        expected = {key: item[key] for key in ('id', 'size', 'digest')}
        for key, value in [('name', label), ('label', item['name']), ('size', 999),
                           ('digest', 'sha256:' + '0' * 64), ('id', 100), ('state', 'new')]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'Published asset verification'):
                anime.verify_asset({**item, key: value}, expected, label)
        self.assertEqual(anime.verify_asset(item, expected, label)['id'], 99)

    def test_stage_to_complete_replaces_normalized_evidence(self):
        label = anime.output_name('clip', 6, 1, 30, 12).removesuffix('.mp4') + '.evidence.json'
        stored = anime.asset_name(label)
        allowed = anime.expected_names('clip', 12)
        records = {}
        calls = []
        def upload(repo, release_id, path, name):
            item = asset(anime.asset_name(name), path.read_bytes(), 100 + len(calls), name)
            records[item['id']] = item
            calls.append(('POST', name))
            return anime.verify_asset(item, release.local_asset(path), name)
        def api(endpoint):
            return dict(records[int(endpoint.rsplit('/', 1)[1])])
        def write(*args, **kwargs):
            method, endpoint = args[4:6]
            identity = int(endpoint.rsplit('/', 1)[1])
            if method == 'DELETE':
                del records[identity]
            else:
                records[identity].update(name=args[7].removeprefix('name='), label=args[9].removeprefix('label='))
            calls.append((method, identity))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'case.json'
            with patch.object(anime, 'all_assets', side_effect=lambda *_: list(records.values())), \
                 patch.object(anime, 'exact_upload', side_effect=upload), \
                 patch.object(release, 'api', side_effect=api), patch.object(release, 'gh', side_effect=write):
                path.write_bytes(b'encoded_decoded')
                first = anime.publish_asset('o/r', 9, path, label, allowed, '123', '1')
                path.write_bytes(b'complete')
                second = anime.publish_asset('o/r', 9, path, label, allowed, '123', '1')
                self.assertEqual(len(records), 1)
                self.assertNotEqual(first['id'], second['id'])
                self.assertEqual(second['name'], stored)
                self.assertEqual(second['label'], label)
                self.assertEqual(second['digest'], release.local_asset(path)['digest'])
                self.assertEqual([c[0] for c in calls], ['POST', 'POST', 'DELETE', 'PATCH'])
                self.assertEqual(anime.publish_asset('o/r', 9, path, label, allowed, '123', '1'), second)
                self.assertEqual(len(calls), 4)


if __name__ == '__main__':
    unittest.main()
