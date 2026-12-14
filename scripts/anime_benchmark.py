#!/usr/bin/env python3
# Requirements: six native SVT-AV1 prefix samples from one authorized private Release.
# Unknowns: source cadence/format, free disk, server preservation of brackets, PAT validity.
# Follow-up: CAMBI, GOP and SCM experiments; no full-film encoding in this stage.
# Optimization: one reconstructed source, bounded prefix decode, no lossless reference copy.
# Risks/verification: private files/logs stay on Runner; exact asset name/label/digest, no overwrite.
"""F4-D0/D1 private sample benchmark; separate credential-bearing phases."""

import argparse
from fractions import Fraction
import hashlib
import http.client
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
from urllib.parse import quote, urlencode

import release_av1 as release

CASES = ((6, 1, 30), (6, 1, 36), (4, 1, 30), (8, 1, 28), (6, 0, 30), (6, 5, 36))
PIXELS = {'yuv420p': 8, 'yuv420p10le': 10}
TUNES = {0: 'VQ', 1: 'PSNR', 5: 'VMAF'}
ATTRS = ('width', 'height', 'pix_fmt', 'r_frame_rate', 'sample_aspect_ratio',
         'color_range', 'color_space', 'color_transfer', 'color_primaries', 'chroma_location')
UNKNOWN = (None, '', 'N/A', 'unknown', 'unspecified', '0:1')


class ValidationError(ValueError):
    """Fixed validation messages that are safe in public Actions logs."""


def check(condition, message):
    if not condition:
        raise ValidationError(message)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


# User-approved direct target; no additional configuration Secret.
SOURCE = {
    'release_url': 'https://github.com/Grinch27/gh-cache/releases/tag/test-media-20261024-liuying',
    'source_name': 'liuying-xjiaotuan.mp4',
    'release_id': 422625936,
    'source_size': 6856427702,
    'part_sha256': [
        'd74ddb4ad7c47037fa7a7be27e564299e8c0a46f93b54e3351141d6717b7701e',
        'b36e00423e586841e8b17799619dec12e49ee2ada3991a1e33bce0e5c5339d92',
        '79d565fb32c80fc41ee4e5890c54b7a285a1ad93fbbcc056d3d4971397823b72',
        '405894f98f59a895c41497db6d6ce264d6daa6ac4ed5f9e06418094a09b7121a',
    ],
}
APPROVED_BEFORE = '73ddd8c7cdad8cea096ee30b153123f0fe8899b1'


def source_config():
    check(os.environ.get('GITHUB_EVENT_NAME') == 'push' and
          os.environ.get('GITHUB_RUN_ATTEMPT') == '1',
          'Private run not authorized for this event/attempt')
    event = read_json(Path(os.environ['GITHUB_EVENT_PATH']))
    check(event.get('before') == APPROVED_BEFORE and
          event.get('after') == os.environ.get('GITHUB_SHA') and
          event.get('ref') == 'refs/heads/main',
          'Private run not authorized for this push')
    repo, tag = release.release_target(SOURCE['release_url'])
    return SOURCE, repo, tag


def all_assets(repo, release_id):
    assets = []
    page = 1
    while True:
        batch = release.api(f'repos/{repo}/releases/{release_id}/assets?per_page=100&page={page}')
        assets.extend(batch)
        if len(batch) < 100:
            return assets
        page += 1


def resolve_source(config, repo, tag):
    check(bool(os.environ.get('GH_TOKEN')), 'READONLY is unavailable')
    check(release.api(f'repos/{repo}').get('visibility') == 'private', 'Source repository is not private')
    info = release.api(f'repos/{repo}/releases/tags/{quote(tag, safe="")}')
    check(info['id'] == config['release_id'] and not info.get('draft') and not info.get('immutable'),
          'Source Release does not match the authorized mutable Release')
    assets = all_assets(repo, info['id'])
    selected, split = release.source_assets(assets, source_name=config['source_name'])
    check(split and len(selected) == 4, 'Expected four ordered source parts')
    check(sum(a['size'] for a in selected) == config['source_size'], 'Unexpected source size')
    check([release.digest(a) for a in selected] == config['part_sha256'], 'Source part metadata changed')
    return info, assets, selected


def check_write_read(repo, tag, release_id):
    check(bool(os.environ.get('GH_RELEASE_WRITE_TOKEN')), 'WRITEONLY is unavailable')
    data = json.loads(release.gh('api', '--hostname', 'github.com',
                                f'repos/{repo}/releases/tags/{quote(tag, safe="")}',
                                timeout=120, write=True))
    check(data['id'] == release_id, 'WRITEONLY cannot identify the same Release')


def prepare(work):
    config, repo, tag = source_config()
    info, assets, selected = resolve_source(config, repo, tag)
    expected = release.original_digest(repo, assets)
    check(shutil.disk_usage(work.parent).free >= config['source_size'] + 2_000_000_000,
          'Insufficient Runner disk space')
    work.mkdir(mode=0o700, exist_ok=False)
    combined = hashlib.sha256()
    with (work / 'source.mp4').open('x+b') as sink:
        for index, asset in enumerate(selected, 1):
            release.download(repo, asset, sink, combined)
            print(f'input_part={index}/4 verified', flush=True)
    check(combined.hexdigest() == expected, 'Reconstructed source checksum mismatch')
    write_json(work / 'input.json', {'release_id': info['id'], 'name': config['source_name'],
                                     'sha256': expected, 'bytes': config['source_size']})
    print('input_ready=true', flush=True)


def child_env():
    return {k: v for k, v in release.encoder_env().items()
            if k not in ('READ_TOKEN', 'WRITE_TOKEN')}


def probe(path):
    result = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                             '-show_streams', '-of', 'json', str(path)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=child_env(), check=True)
    streams = json.loads(result.stdout)['streams']
    check(len(streams) == 1, 'Cannot identify primary video stream')
    return streams[0]


def run_ffmpeg(work, label, args):
    # Native logs can contain filenames, paths and metadata. Never send them to public stdout.
    with (work / f'{label}.log').open('w+b') as log:
        result = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-xerror', '-benchmark', *args],
                                cwd=work, env=child_env(), stdout=log, stderr=subprocess.STDOUT,
                                check=False)
        check(result.returncode == 0, f'FFmpeg {label.split("-")[0]} failed')
        log.seek(0)
        return log.read().decode('utf-8', errors='replace')


def bench(log):
    times = re.findall(r'bench: utime=([\d.]+)s stime=([\d.]+)s rtime=([\d.]+)s', log)
    rss = re.findall(r'bench: maxrss=(\d+)KiB', log)
    check(bool(times and rss), 'Missing native benchmark measurements')
    u, s, r = map(float, times[-1])
    check(r > 0, 'Invalid elapsed time')
    return {'user_seconds': u, 'system_seconds': s, 'seconds': r, 'rss_kib': int(rss[-1])}


def frame_progress(path):
    text = path.read_text(encoding='utf-8')
    frames = re.findall(r'^frame=(\d+)$', text, re.M)
    check(bool(frames) and 'progress=end' in text, 'Missing terminal decode frame count')
    return int(frames[-1])


def cadence(log, frames, fps):
    bases = re.findall(r'config in time_base:\s*(\d+/\d+)', log)
    check(bool(bases), 'Missing source time base')
    tb = Fraction(bases[0])
    check(all(Fraction(b) == tb for b in bases), 'Video time base changed')
    rows = re.findall(r'\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:.*?\bi:([PTB]).*?\biskey:(\d)', log)
    check(len(rows) >= frames, 'Missing decoded frame timestamps')
    rows = rows[:frames]
    check(frames > 0, 'Empty sample')
    first = int(rows[0][1])
    for index, (number, pts, interlace, _) in enumerate(rows):
        check(int(number) == index and interlace == 'P', 'Nonprogressive or discontinuous source')
        # Allow one timestamp tick of container quantization, not a variable-rate conversion.
        check(abs((int(pts) - first) * tb - Fraction(index, 1) / fps) <= tb,
              'Variable or discontinuous frame cadence; no frame-rate conversion authorized')
        if index:
            check(int(pts) > int(rows[index - 1][1]), 'Non-increasing timestamps')
    return {'time_base': str(tb), 'key_frames': sum(int(row[3]) for row in rows)}


def decode(work, name, limit, fps, pixel, motion=False):
    progress = work / f'decode-{name}.progress'
    vf = 'showinfo=checksum=0'
    if motion:
        vf += ',signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=source-motion.txt'
    args = ['-noautorotate', '-i', name, '-map', '0:v:0', '-an', '-sn', '-dn',
            '-vf', vf, '-pix_fmt', '+' + pixel, '-fps_mode', 'passthrough']
    if limit is not None:
        args += ['-frames:v', str(limit)]
    log = run_ffmpeg(work, 'decode-' + name, [*args, '-nostats', '-progress', str(progress), '-f', 'null', '-'])
    n = frame_progress(progress)
    result = {**cadence(log, n, fps), **bench(log), 'frames': n}
    return result


def percentile(values, fraction):
    values = sorted(values)
    check(bool(values), 'Missing frame-level measurements')
    return values[max(0, min(len(values) - 1, int((len(values) - 1) * fraction)))]


def sample_motion(work, n, depth):
    text = (work / 'source-motion.txt').read_text(encoding='utf-8')
    values = [float(x) / (2 ** (depth - 8)) for x in re.findall(r'lavfi\.signalstats\.YDIF=([\d.]+)', text)]
    check(len(values) >= n, 'Missing source motion statistics')
    values = values[1:n]  # First frame has no previous-frame comparison.
    if not values:
        return {'pairs': 0}
    return {'pairs': len(values), 'ydif_mean_8bit': statistics.fmean(values),
            'ydif_p50_8bit': percentile(values, .5), 'ydif_p95_8bit': percentile(values, .95),
            'ydif_le_1_fraction': sum(v <= 1 for v in values) / len(values)}


def compare_format(source, output):
    check(output.get('codec_name') == 'av1', 'Output is not AV1')
    for key in ATTRS:
        if source.get(key) in UNKNOWN:
            continue
        if key == 'r_frame_rate':
            check(Fraction(source[key]) == Fraction(output[key]), 'Output frame rate changed')
        else:
            check(source[key] == output.get(key), f'Output {key} changed')


def packet_stats(work, name):
    raw = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_packets',
                          '-show_entries', 'packet=size,flags', '-of', 'json', name], cwd=work,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=child_env(), check=True)
    packets = json.loads(raw.stdout)['packets']
    sizes = [int(p['size']) for p in packets]
    keys = [int(p['size']) for p in packets if 'K' in p.get('flags', '')]
    check(bool(sizes and keys), 'Missing packet/keyframe measurements')
    return {'packet_bytes': sum(sizes), 'packets': len(sizes), 'key_packets': len(keys),
            'key_packet_bytes': sum(keys), 'packet_p50': percentile(sizes, .5),
            'packet_p95': percentile(sizes, .95)}


def metrics(work, name, n, fps):
    align = f'settb=expr={fps.denominator}/{fps.numerator},setpts=N'
    graph = (f'[0:v]{align},split=3[dv][dp][ds];[1:v]trim=end_frame={n},{align},split=3[rv][rp][rs];'
             '[dv][rv]libvmaf=n_threads=4:shortest=1:repeatlast=0:log_fmt=json:log_path=metric.json[v];'
             '[dp][rp]psnr=shortest=1:repeatlast=0[p];[ds][rs]ssim=shortest=1:repeatlast=0[s]')
    # Bound reference decoding as well as the exact trim; allow timestamp rounding/reordering.
    reference_seconds = str(float(Fraction(n + 8, 1) / fps + 1))
    log = run_ffmpeg(work, 'metric-' + name, ['-noautorotate', '-i', name, '-noautorotate', '-t', reference_seconds, '-i', 'source.mp4',
                     '-filter_complex', graph, '-map', '[v]', '-map', '[p]', '-map', '[s]', '-an', '-f', 'null', '-'])
    d = read_json(work / 'metric.json')
    check(len(d['frames']) == n, 'Metric frame count mismatch')
    scores = [float(x['metrics']['vmaf']) for x in d['frames']]
    psnr = re.findall(r'PSNR y:([\d.inf]+) u:([\d.inf]+) v:([\d.inf]+) average:([\d.inf]+)', log)
    ssim = re.findall(r'SSIM Y:([\d.]+).*? All:([\d.]+)', log)
    check(bool(psnr and ssim), 'Missing PSNR/SSIM measurements')
    return {'vmaf': d['pooled_metrics']['vmaf']['mean'], 'vmaf_p5': percentile(scores, .05),
            'psnr_yuv_average': list(psnr[-1]), 'ssim_y': float(ssim[-1][0]), 'ssim': float(ssim[-1][1])}


def output_name(stem, p, t, c, n, suffix=''):
    scope = 'full' if n is None else f'first{n}'
    return f'{stem}[av1-svt-p{p}-t{t}-crf{c}-{scope}{suffix}].mp4'


def benchmark(work):
    source = probe(work / 'source.mp4')
    pixel = source.get('pix_fmt')
    check(pixel in PIXELS, 'Unsupported native pixel format; no conversion authorized')
    check(source.get('field_order') in ('progressive', *UNKNOWN), 'Interlaced input is unsupported')
    check(source.get('color_transfer') not in ('smpte2084', 'arib-std-b67'), 'HDR validation is outside this stage')
    check(not any(x.get('rotation', 0) for x in source.get('side_data_list', [])), 'Rotated video is outside this stage')
    fps = Fraction(source['r_frame_rate'])
    check(fps > 0, 'Invalid native frame rate')
    cap = fps.numerator * 60 // fps.denominator
    check(cap > 0, 'Empty frame cap')
    original = decode(work, 'source.mp4', cap, fps, pixel, motion=True)
    n = original['frames']
    check(0 < n <= cap, 'Source frame cap mismatch')
    src_meta = read_json(work / 'input.json')
    report = {'stage': 'F4-D0/D1', 'scope': 'video-only first N decoded frames',
              'source': {**src_meta, 'format': {k: source.get(k) for k in (*ATTRS, 'codec_name', 'nb_frames')},
                         'frame_limit': cap, 'actual_frames': n, 'prefix_decode': original,
                         'motion': sample_motion(work, n, PIXELS[pixel])},
              'run_id': os.environ['GITHUB_RUN_ID'], 'attempt': os.environ['GITHUB_RUN_ATTEMPT'],
              'commit': os.environ.get('GITHUB_SHA'),
              'build': (Path(os.environ['FFMPEG_PREFIX']) / 'build-info.txt').read_text(), 'cases': []}
    print('source_summary=' + json.dumps({'width': source['width'], 'height': source['height'],
          'bit_depth': PIXELS[pixel], 'fps': str(fps), 'frame_limit': cap, 'actual_frames': n,
          'key_frames': original['key_frames'], 'motion': report['source']['motion']}), flush=True)
    for p, t, c in CASES:
        label = f'p{p}-t{t}-crf{c}'
        name = label + '.mp4'
        check(shutil.disk_usage(work).free >= 512 * 1024**2, 'Insufficient space for next sample')
        args = ['-noautorotate', '-i', 'source.mp4', '-map', '0:v:0', '-map_metadata', '-1', '-map_chapters', '-1',
                '-an', '-sn', '-dn', '-c:v', 'libsvtav1', '-preset', str(p), '-crf', str(c),
                '-svtav1-params', f'tune={t}', '-pix_fmt', '+' + pixel, '-fps_mode', 'passthrough',
                '-frames:v', str(n), '-tag:v', 'av01', '-movflags', '+faststart', name]
        log = run_ffmpeg(work, 'encode-' + label, args)
        check(re.search(r'preset / tune / pred struct\s*:\s*' + str(p) + r'\s*/\s*' + TUNES[t] + r'\s*/\s*random access', log) is not None,
              'Native Preset/Tune confirmation missing')
        check(re.search(r'BRC mode / rate factor\s*:\s*CRF\s*/\s*' + str(c) + r'(?:\.0+)?\s', log) is not None,
              'Native CRF confirmation missing')
        out = work / name
        check(0 < out.stat().st_size <= release.ASSET_LIMIT, 'Sample exceeds single-asset size limit')
        compare_format(source, probe(out))
        decoded = decode(work, name, None, fps, pixel)
        check(decoded['frames'] == n, 'Independent decoded frame count mismatch')
        measured = {'preset': p, 'tune': t, 'crf': c, 'frames': n, 'local_name': name,
                    'file_bytes': out.stat().st_size, 'encode': bench(log), 'decode': decoded,
                    'command': args, **packet_stats(work, name), **metrics(work, name, n, fps)}
        report['cases'].append(measured)
        write_json(work / 'report.json', report)
        summary = {k: v for k, v in measured.items() if k not in ('command', 'local_name')}
        print('case_summary=' + json.dumps(summary, allow_nan=False), flush=True)
    print('benchmark=pass cases=6', flush=True)


def exact_upload(repo, release_id, path, name):
    """Upload one new asset; enforce exact stored name and label, never clobber."""
    check(bool(os.environ.get('GH_RELEASE_WRITE_TOKEN')), 'WRITEONLY is unavailable')
    expected = release.local_asset(path)
    query = urlencode({'name': name, 'label': name})
    conn = http.client.HTTPSConnection('uploads.github.com', timeout=1800)
    try:
        with path.open('rb') as stream:
            conn.request('POST', f'/repos/{repo}/releases/{release_id}/assets?{query}', body=stream,
                         headers={'Authorization': 'Bearer ' + os.environ['GH_RELEASE_WRITE_TOKEN'],
                                  'Accept': 'application/vnd.github+json', 'User-Agent': 'ffmpeg-release-benchmark',
                                  'Content-Type': mimetypes.guess_type(name)[0] or 'application/octet-stream',
                                  'Content-Length': str(expected['size'])})
            response = conn.getresponse()
            raw = response.read()
            check(response.status == 201, 'Release upload failed (no overwrite attempted)')
    finally:
        conn.close()
    item = json.loads(raw)
    check(item.get('state') == 'uploaded' and item.get('size') == expected['size'] and
          item.get('digest') == expected['digest'], 'New asset size/digest mismatch')
    identity = item['id']
    endpoint = f'repos/{repo}/releases/assets/{identity}'
    if item.get('name') != name or item.get('label') != name:
        # Only this upload's returned asset ID; never modify pre-existing assets.
        try:
            release.gh('api', '--hostname', 'github.com', '--method', 'PATCH', endpoint,
                       '-f', f'name={name}', '-f', f'label={name}', write=True, timeout=120)
        except Exception:
            raise ValidationError('New asset created but exact name/label update failed; asset may remain') from None
    item = release.api(endpoint)
    check(item.get('id') == identity and item.get('state') == 'uploaded' and
          item.get('name') == name and item.get('label') == name and
          item.get('size') == expected['size'] and item.get('digest') == expected['digest'],
          'Exact bracket name/label verification failed; newly uploaded asset may remain')
    return {'id': identity, 'name': name, 'label': name, 'size': item['size'], 'digest': item['digest']}


def unique_name(base, extension, existing, run, attempt):
    name = base + ']' + extension
    if name in existing:
        name = base + f'-r{run}-a{attempt}]' + extension
    check(name not in existing, 'Release name collision; no overwrite authorized')
    return name


def publish(work):
    config, repo, tag = source_config()
    info, assets, _ = resolve_source(config, repo, tag)
    check_write_read(repo, tag, info['id'])
    report = read_json(work / 'report.json')
    check(report['source']['release_id'] == info['id'] and report['source']['name'] == config['source_name'] and
          report['source']['bytes'] == config['source_size'] and
          report['source']['sha256'] == release.original_digest(repo, assets), 'Source identity changed before publication')
    check([(r['preset'], r['tune'], r['crf']) for r in report['cases']] == list(CASES), 'Six completed cases required')
    run, attempt = report['run_id'], report['attempt']
    check(run.isdecimal() and attempt.isdecimal(), 'Invalid run identity')
    n = report['source']['actual_frames']
    stem = Path(config['source_name']).stem
    existing = {a['name'] for a in assets}
    for r in report['cases']:
        base = output_name(stem, r['preset'], r['tune'], r['crf'], n).removesuffix('].mp4')
        name = unique_name(base, '.mp4', existing, run, attempt)
        r['asset'] = exact_upload(repo, info['id'], work / r['local_name'], name)
        existing.add(name)
        print(f'video_upload={r["preset"]}/{r["tune"]}/{r["crf"]} verified', flush=True)
    base = f'{stem}[av1-svt-f4-d1-first{n}'
    # Keep both reports in the same run-specific name group if either name collides.
    if any(base + ']' + ext in existing for ext in ('.report.json', '.report.md')):
        base += f'-r{run}-a{attempt}'
    check(not any(base + ']' + ext in existing for ext in ('.report.json', '.report.md')), 'Report name collision')
    report['status'] = 'complete'
    write_json(work / 'report.json', report)
    lines = ['# F4-D1 video-only sample benchmark', '', f'Frames: {n}', '',
             '| Preset | Tune | CRF | Packet bytes | VMAF | PSNR avg | SSIM | Encode seconds |',
             '|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in report['cases']:
        lines.append(f'| {r["preset"]} | {r["tune"]} | {r["crf"]} | {r["packet_bytes"]} | '
                     f'{r["vmaf"]:.6f} | {r["psnr_yuv_average"][3]} | {r["ssim"]:.6f} | {r["encode"]["seconds"]:.3f} |')
    (work / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    exact_upload(repo, info['id'], work / 'report.md', base + '].report.md')
    exact_upload(repo, info['id'], work / 'report.json', base + '].report.json')
    print('publication=pass videos=6 reports=2 exact_names=true', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('preflight', 'prepare', 'benchmark', 'publish'))
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.phase == 'preflight':
            config, repo, tag = source_config()
            info, _, _ = resolve_source(config, repo, tag)
            check_write_read(repo, tag, info['id'])
            print('source_and_read_checks=pass; write permission not yet exercised')
        else:
            {'prepare': prepare, 'benchmark': benchmark, 'publish': publish}[args.phase](args.work.resolve())
    except Exception as error:
        # Only our fixed validation messages, not upstream responses/paths/commands.
        # Untrusted library errors may contain private values; emit only fixed phase/type.
        message = str(error) if isinstance(error, ValidationError) else type(error).__name__
        print(f'::error::F4-D {args.phase} failed: {message}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
