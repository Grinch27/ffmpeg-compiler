#!/usr/bin/env python3
# Requirements: six native SVT-AV1 prefix samples from one authorized private Release.
# Unknowns: source cadence/format, free disk, remote replacement behavior, PAT validity.
# Follow-up: CAMBI, GOP and SCM experiments; no full-film encoding in this stage.
# Optimization: one reconstructed source, bounded prefix decode, no lossless reference copy.
# Risks/verification: scoped same-name replacement; stage before deleting old derived asset.
# Pending: real GitHub normalized-name replacement and full 4K60 evaluation; never overwrite source/history.
# Publish all case evidence, but only the final quality-constrained smallest video.
# F4-D1-F2: persist encoded/decoded evidence before metric calculation.
# F4-D1-F3: GitHub stores dot-separated Name and exact bracketed Label.
# Follow-up: native 4K VMAF, XPSNR and CAMBI capability research; retain current model.
"""F4-D0/D1 private sample benchmark; separate credential-bearing phases."""

import argparse
from fractions import Fraction
import hashlib
import http.client
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import time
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
APPROVED_BEFORE = '52056c2286bd862ac295b082f1f938c63b2114ca'
# Immutable protection of the 17 pre-experiment assets, even if later renamed.
PROTECTED_ASSET_IDS = frozenset({672545382, 672545327, 678667447, 678667374,
    678564721, 678564407, 678564891, 678564546, 678564655, 671802815,
    671818049, 671831119, 671847738, 671791429, 671791863, 671792070, 671791663})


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
    """Retain native stderr and full progress; only numeric progress is public."""
    args = list(args)
    progress_path = work / f'{label}.progress'
    if '-progress' in args:
        index = args.index('-progress')
        progress_path = work / args[index + 1]
        del args[index:index + 2]
    if '-nostats' not in args:
        args.insert(0, '-nostats')
    check(re.fullmatch(r'(?:encode|decode|metric)-[A-Za-z0-9.-]+', label) is not None,
          'Invalid diagnostic label')
    command = ['ffmpeg', '-hide_banner', '-nostdin', '-xerror', '-benchmark',
               '-stats_period', '1', '-progress', 'pipe:1', *args]
    write_json(work / f'{label}.command.json', command)
    start = time.monotonic()
    last = start - 15
    fields = {}
    print(f'phase_begin={label}', flush=True)
    with (work / f'{label}.log').open('wb') as log, progress_path.open('wb') as progress:
        with subprocess.Popen(command, cwd=work, env=child_env(), stdout=subprocess.PIPE,
                              stderr=log) as process:
            for line in process.stdout:
                progress.write(line)
                progress.flush()
                key, sep, value = line.decode('utf-8', errors='replace').strip().partition('=')
                value = value.strip()
                if sep and key in ('frame', 'fps', 'total_size', 'out_time_us', 'speed'):
                    if re.fullmatch(r'-?\d+(?:\.\d+)?x?', value):
                        fields[key] = value
                if key == 'progress' and value in ('continue', 'end'):
                    now = time.monotonic()
                    if now - last >= 15 or value == 'end':
                        numeric = ' '.join(f'{k}={v}' for k, v in fields.items())
                        print(f'phase_progress={label} elapsed={now-start:.1f}s {numeric} progress={value}', flush=True)
                        last = now
                    fields.clear()
            status = process.wait()
    print(f'phase_end={label} exit={status} elapsed={time.monotonic()-start:.1f}s', flush=True)
    check(status == 0, f'FFmpeg {label.split("-")[0]} failed')
    check('progress=end' in progress_path.read_text(), 'Missing terminal FFmpeg progress')
    return (work / f'{label}.log').read_text(encoding='utf-8', errors='replace')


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
                          '-show_entries', 'packet=pts,dts,duration,size,flags', '-of', 'json', name], cwd=work,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=child_env(), check=True)
    (work / f'packets-{name}.json').write_bytes(raw.stdout)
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
             f'[dv][rv]libvmaf=n_threads=4:shortest=1:repeatlast=0:log_fmt=json:log_path=metric-{name}.json[v];'
             f'[dp][rp]psnr=stats_file=psnr-{name}.txt:stats_version=2:shortest=1:repeatlast=0[p];'
             f'[ds][rs]ssim=stats_file=ssim-{name}.txt:shortest=1:repeatlast=0[s]')
    # Bound reference decoding as well as the exact trim; allow timestamp rounding/reordering.
    reference_seconds = str(float(Fraction(n + 8, 1) / fps + 1))
    log = run_ffmpeg(work, 'metric-' + name, ['-noautorotate', '-i', name, '-noautorotate', '-t', reference_seconds, '-i', 'source.mp4',
                     '-filter_complex', graph, '-map', '[v]', '-map', '[p]', '-map', '[s]', '-an', '-f', 'null', '-'])
    d = read_json(work / f'metric-{name}.json')
    check(len(d['frames']) == n, 'Metric frame count mismatch')
    for metric in ('psnr', 'ssim'):
        rows = re.findall(r'^n:\s*\d+', (work / f'{metric}-{name}.txt').read_text(), re.M)
        check(len(rows) == n, 'Per-frame metric count mismatch')
    scores = [float(x['metrics']['vmaf']) for x in d['frames']]
    psnr = re.findall(r'PSNR y:([\d.inf]+) u:([\d.inf]+) v:([\d.inf]+) average:([\d.inf]+)', log)
    ssim = re.findall(r'SSIM Y:([\d.]+).*? All:([\d.]+)', log)
    check(bool(psnr and ssim), 'Missing PSNR/SSIM measurements')
    return {'vmaf': d['pooled_metrics']['vmaf']['mean'], 'vmaf_p1': percentile(scores, .01),
            'vmaf_p5': percentile(scores, .05), 'vmaf_p50': percentile(scores, .5), 'vmaf_min': min(scores),
            'psnr_yuv_average': list(psnr[-1]), 'ssim_y': float(ssim[-1][0]), 'ssim': float(ssim[-1][1]),
            'quality_benchmark': bench(log)}


def output_name(stem, p, t, c, n, suffix=''):
    scope = 'full' if n is None else f'first{n}'
    return f'{stem}[av1-svt-p{p}-t{t}-crf{c}-{scope}{suffix}].mp4'


def encoding_statistics(work, label, n):
    pre = (work / f'enc-pre-{label}.txt').read_text().splitlines()
    check(len(pre) == n, 'Encoder input frame count mismatch')
    result = {'encoder_input_frames': len(pre)}
    for prefix in ('enc-post', 'mux-pre'):
        rows = [line.split() for line in (work / f'{prefix}-{label}.txt').read_text().splitlines()]
        check(bool(rows) and all(len(row) == 6 for row in rows), 'Missing or malformed packet statistics')
        result[prefix.replace('-', '_') + '_packets'] = len(rows)
        result[prefix.replace('-', '_') + '_bytes'] = sum(int(row[4]) for row in rows)
    return result


def evidence_files(work, label, name, *, complete=True):
    names = ['source-probe.json', 'source-motion.txt', 'decode-source.mp4.log',
             'decode-source.mp4.progress', 'decode-source.mp4.command.json',
             f'probe-{name}.json', f'packets-{name}.json', f'enc-pre-{label}.txt',
             f'enc-post-{label}.txt', f'mux-pre-{label}.txt']
    phases = [f'encode-{label}', f'decode-{name}']
    if complete:
        names.extend((f'metric-{name}.json', f'psnr-{name}.txt', f'ssim-{name}.txt'))
        phases.append(f'metric-{name}')
    for phase in phases:
        names.extend(f'{phase}.{ext}' for ext in ('log', 'progress', 'command.json'))
    records = {}
    for file in names:
        data = (work / file).read_bytes()
        encoding = 'utf-8'
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            # Preserve every original byte even if private metadata is not UTF-8.
            encoding = 'latin-1'
            text = data.decode(encoding)
        records[file] = {'encoding': encoding, 'content': text, 'bytes': len(data),
                         'sha256': hashlib.sha256(data).hexdigest()}
    return records


def benchmark(work):
    source = probe(work / 'source.mp4')
    write_json(work / 'source-probe.json', source)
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
    check((source['width'], source['height'], pixel, fps, n) == (3840, 2160, 'yuv420p', 60, 3600),
          'Fixed F4-D0 native sample changed')
    src_meta = read_json(work / 'input.json')
    report = {'stage': 'F4-D1-F3', 'scope': 'video-only first N decoded frames',
              'source': {**src_meta, 'format': {k: source.get(k) for k in (*ATTRS, 'codec_name', 'nb_frames')},
                         'frame_limit': cap, 'actual_frames': n, 'prefix_decode': original,
                         'motion': sample_motion(work, n, PIXELS[pixel])},
              'run_id': os.environ['GITHUB_RUN_ID'], 'attempt': os.environ['GITHUB_RUN_ATTEMPT'],
              'commit': os.environ.get('GITHUB_SHA'),
              'build': (Path(os.environ['FFMPEG_PREFIX']) / 'build-info.txt').read_text(),
              'runner_cpu': json.loads(subprocess.check_output(['lscpu', '-J'], env=child_env())),
              'cases': []}
    config, repo, info = publication_context(report)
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
                '-frames:v', str(n), '-tag:v', 'av01', '-movflags', '+faststart',
                '-stats_enc_pre:v', f'enc-pre-{label}.txt', '-stats_enc_pre_fmt:v', '{n} {tb} {pts}',
                '-stats_enc_post:v', f'enc-post-{label}.txt', '-stats_enc_post_fmt:v', '{n} {tb} {pts} {dts} {size} {key}',
                '-stats_mux_pre:v', f'mux-pre-{label}.txt', '-stats_mux_pre_fmt:v', '{n} {tb} {pts} {dts} {size} {key}', name]
        log = run_ffmpeg(work, 'encode-' + label, args)
        check(re.search(r'preset / tune / pred struct\s*:\s*' + str(p) + r'\s*/\s*' + TUNES[t] + r'\s*/\s*random access', log) is not None,
              'Native Preset/Tune confirmation missing')
        check(re.search(r'BRC mode / rate factor\s*:\s*CRF\s*/\s*' + str(c) + r'(?:\.0+)?\s', log) is not None,
              'Native CRF confirmation missing')
        out = work / name
        check(0 < out.stat().st_size <= release.ASSET_LIMIT, 'Sample exceeds single-asset size limit')
        print(f'phase_begin=probe-{label}', flush=True)
        output_probe = probe(out)
        write_json(work / f'probe-{name}.json', output_probe)
        compare_format(source, output_probe)
        decoded = decode(work, name, None, fps, pixel)
        check(decoded['frames'] == n, 'Independent decoded frame count mismatch')
        measured = {'preset': p, 'tune': t, 'crf': c, 'frames': n, 'local_name': name,
                    'file_bytes': out.stat().st_size, 'encode': bench(log), 'decode': decoded,
                    'command': args, **encoding_statistics(work, label, n),
                    **packet_stats(work, name)}
        # Commit only evidence (never the intermediate MP4) before the long metric phase.
        publish_case(work, report, measured, config, repo, info['id'], complete=False)
        measured.update(metrics(work, name, n, fps))
        summary = {k: v for k, v in measured.items()
                   if k not in ('command', 'local_name', 'evidence_asset', 'output_identity', 'evidence_status')}
        print('case_summary=' + json.dumps(summary, allow_nan=False), flush=True)
        publish_case(work, report, measured, config, repo, info['id'])
        report['cases'].append(measured)
        write_json(work / 'report.json', report)
    print('benchmark=pass cases=6', flush=True)


def asset_name(label):
    """Map only benchmark labels and internal staging labels to stored names."""
    match = re.fullmatch(
        r'([A-Za-z0-9][A-Za-z0-9._-]*)\[(av1-svt-(?:p\d+-t\d+-crf\d+|f4-d1)-first[1-9]\d*)\]'
        r'(\.(?:mp4|evidence\.json|report\.json|report\.md))', label)
    if match:
        return f'{match[1]}.{match[2]}{match[3]}'
    check(re.fullmatch(r'av1-result-stage-\d+-\d+-\d+\.(?:mp4|json|md)', label) is not None,
          'Unsupported benchmark asset label')
    return label


def exact_upload(repo, release_id, path, name):
    """Upload a new asset with canonical stored Name and exact logical Label."""
    check(bool(os.environ.get('GH_RELEASE_WRITE_TOKEN')), 'WRITEONLY is unavailable')
    expected = release.local_asset(path)
    query = urlencode({'name': asset_name(name), 'label': name})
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
    identity = item.get('id')
    check(isinstance(identity, int) and identity > 0 and identity not in PROTECTED_ASSET_IDS,
          'Invalid new asset identity')
    endpoint = f'repos/{repo}/releases/assets/{identity}'
    return verify_asset(release.api(endpoint), {**expected, 'id': identity}, name)


def expected_names(stem, n):
    videos = {output_name(stem, p, t, c, n) for p, t, c in CASES}
    return videos | {name.removesuffix('.mp4') + '.evidence.json' for name in videos} | {
        f'{stem}[av1-svt-f4-d1-first{n}].report.{ext}' for ext in ('json', 'md')}


def verify_asset(item, expected, name):
    check(item.get('state') == 'uploaded' and item.get('name') == asset_name(name) and
          item.get('label') == name and item.get('size') == expected['size'] and
          item.get('digest') == expected['digest'] and
          ('id' not in expected or item.get('id') == expected['id']), 'Published asset verification failed')
    return {key: item[key] for key in ('id', 'name', 'label', 'size', 'digest')}


def publish_asset(repo, release_id, path, name, allowed, run, attempt):
    """Replace only an explicitly named derivative, never the protected 17 assets."""
    check(name in allowed and str(run).isdecimal() and str(attempt).isdecimal(), 'Unauthorized output name/run')
    expected = release.local_asset(path)
    assets = all_assets(repo, release_id)
    stored = asset_name(name)
    identities = {stored.casefold(), name.casefold()}
    collisions = [a for a in assets if a['name'].casefold() in identities or
                  (a.get('label') or '').casefold() in identities]
    check(len(collisions) <= 1, 'Ambiguous output name collision')
    if not collisions:
        return exact_upload(repo, release_id, path, name)
    old = collisions[0]
    check(old['id'] not in PROTECTED_ASSET_IDS and old['name'] == stored and
          old.get('state') == 'uploaded' and old.get('label') == name,
          'Protected or ambiguous same-name asset; no overwrite')
    if old.get('digest') == expected['digest'] and old.get('size') == expected['size'] and old.get('label') == name:
        return verify_asset(old, expected, name)
    # Keep the former artifact until the new bytes exist remotely. A failed final
    # rename leaves a verified staging asset; it is not automatically deleted.
    staged = f'av1-result-stage-{run}-{attempt}-{old["id"]}{Path(name).suffix}'
    check(not any(staged.casefold() in (a['name'].casefold(), (a.get('label') or '').casefold())
                  for a in assets), 'Staging name collision')
    new = exact_upload(repo, release_id, path, staged)
    old_endpoint = f'repos/{repo}/releases/assets/{old["id"]}'
    new_endpoint = f'repos/{repo}/releases/assets/{new["id"]}'
    current = release.api(old_endpoint)
    check(all(current.get(k) == old.get(k) for k in ('id', 'name', 'label', 'state', 'size', 'digest')),
          'Former asset changed during replacement')
    verify_asset(release.api(new_endpoint), {**expected, 'id': new['id']}, staged)
    check(new['id'] != old['id'] and new['id'] not in PROTECTED_ASSET_IDS, 'Invalid staged asset identity')
    release.gh('api', '--hostname', 'github.com', '--method', 'DELETE', old_endpoint, write=True, timeout=120)
    try:
        release.gh('api', '--hostname', 'github.com', '--method', 'PATCH', new_endpoint,
                   '-f', f'name={stored}', '-f', f'label={name}', write=True, timeout=120)
    except Exception:
        raise ValidationError('Replacement uploaded; final rename failed; staging asset retained') from None
    return verify_asset(release.api(new_endpoint), {**expected, 'id': new['id']}, name)


def publication_context(report):
    config, repo, tag = source_config()
    info, assets, _ = resolve_source(config, repo, tag)
    check_write_read(repo, tag, info['id'])
    check(report['source']['release_id'] == info['id'] and report['source']['name'] == config['source_name'] and
          report['source']['bytes'] == config['source_size'] and
          report['source']['sha256'] == release.original_digest(repo, assets), 'Source identity changed before publication')
    return config, repo, info


def publish_case(work, report, row, config, repo, release_id, *, complete=True):
    n = report['source']['actual_frames']
    stem = Path(config['source_name']).stem
    run, attempt = report['run_id'], report['attempt']
    p, t, c = (row[key] for key in ('preset', 'tune', 'crf'))
    check((p, t, c) in CASES and row['frames'] == n, 'Unapproved case or sample size')
    label = f'p{p}-t{t}-crf{c}'
    local = label + '.mp4'
    check(row['local_name'] == local, 'Unexpected local sample name')
    name = output_name(stem, p, t, c, n)
    allowed = expected_names(stem, n)
    identity = release.local_asset(work / local)
    check('output_identity' not in row or row['output_identity'] == identity,
          'Output changed between evidence phases')
    status = 'complete' if complete else 'encoded_decoded'
    # Do not include a stale stage Asset ID in the replacement JSON itself.
    case = {key: value for key, value in row.items()
            if key not in ('evidence_asset', 'evidence_status')}
    case['output_identity'] = identity
    evidence = {**{key: value for key, value in report.items() if key != 'cases'},
                'evidence_status': status, 'case': case,
                'raw': evidence_files(work, label, local, complete=complete)}
    print(f'phase_begin=publish-{label}-{status}', flush=True)
    evidence_path = work / f'{label}.evidence.json'
    write_json(evidence_path, evidence)
    record = publish_asset(repo, release_id, evidence_path,
        name.removesuffix('.mp4') + '.evidence.json', allowed, run, attempt)
    row.update(output_identity=identity, evidence_status=status, evidence_asset=record)
    print(f'case_evidence={p}/{t}/{c} status={status} verified', flush=True)


def select_winner(rows):
    """Choose the smallest measured video without regression on four baseline metrics."""
    check([(r['preset'], r['tune'], r['crf']) for r in rows] == list(CASES),
          'Six completed cases required for winner selection')

    def quality(row):
        values = (float(row['vmaf']), float(row['vmaf_p5']),
                  float(row['psnr_yuv_average'][3]), float(row['ssim']))
        check(all(not math.isnan(v) and v >= 0 for v in values), 'Invalid quality measurement')
        check(all(math.isfinite(values[i]) for i in (0, 1, 3)), 'Non-finite quality measurement')
        check(values[0] <= 100 and values[1] <= 100 and values[3] <= 1,
              'Quality measurement outside expected range')
        check(row['packet_bytes'] > 0 and math.isfinite(row['encode']['seconds']) and
              row['encode']['seconds'] > 0, 'Invalid rate or time measurement')
        return values

    target = quality(rows[0])
    evaluated = [(row, quality(row)) for row in rows]
    eligible = [(row, q) for row, q in evaluated if all(v >= b for v, b in zip(q, target))]
    # Stable matrix order resolves exact ties; no weighted quality score or extrapolation.
    winner, _ = min(eligible, key=lambda item: (item[0]['packet_bytes'],
                   *(-v for v in item[1]), item[0]['encode']['seconds']))
    for row, q in evaluated:
        row['winner_eligible'] = all(v >= b for v, b in zip(q, target))
        row['winner'] = row is winner
    return winner


def publish(work):
    report = read_json(work / 'report.json')
    config, repo, info = publication_context(report)
    check([(r['preset'], r['tune'], r['crf']) for r in report['cases']] == list(CASES), 'Six completed cases required')
    run, attempt = report['run_id'], report['attempt']
    n = report['source']['actual_frames']
    stem = Path(config['source_name']).stem
    allowed = expected_names(stem, n)
    assets = {a['id']: a for a in all_assets(repo, info['id'])}
    for row in report['cases']:
        check(row.get('evidence_status') == 'complete', 'Incomplete case evidence; no winner publication')
        name = output_name(stem, row['preset'], row['tune'], row['crf'], n)
        record = row['evidence_asset']
        verify_asset(assets.get(record['id'], {}), record, name.removesuffix('.mp4') + '.evidence.json')
    winner = select_winner(report['cases'])
    name = output_name(stem, winner['preset'], winner['tune'], winner['crf'], n)
    local = work / winner['local_name']
    check(release.local_asset(local) == winner['output_identity'], 'Selected output changed since evidence')
    winner['asset'] = publish_asset(repo, info['id'], local, name, allowed, run, attempt)
    report['selection'] = {'policy': 'minimum packet bytes subject to baseline VMAF mean/P5, PSNR average and SSIM non-regression',
                           'baseline': list(CASES[0]), 'winner': [winner[k] for k in ('preset', 'tune', 'crf')],
                           'asset': winner['asset']}
    base = f'{stem}[av1-svt-f4-d1-first{n}]'
    report['status'] = 'complete'
    lines = ['# F4-D1 video-only sample benchmark', '', f'Run: {run}, attempt: {attempt}', f'Frames: {n}', '',
             'Selection: ' + report['selection']['policy'],
             f'Winner: {winner["preset"]}/{winner["tune"]}/{winner["crf"]}', '',
             '| Preset | Tune | CRF | Packet bytes | VMAF | PSNR avg | SSIM | Encode seconds | Eligible | Selected |',
             '|---:|---:|---:|---:|---:|---:|---:|---:|---|---|']
    for r in report['cases']:
        lines.append(f'| {r["preset"]} | {r["tune"]} | {r["crf"]} | {r["packet_bytes"]} | '
                     f'{r["vmaf"]:.6f} | {r["psnr_yuv_average"][3]} | {r["ssim"]:.6f} | {r["encode"]["seconds"]:.3f} | {r["winner_eligible"]} | {r["winner"]} |')
    (work / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    write_json(work / 'report.json', report)
    publish_asset(repo, info['id'], work / 'report.md', base + '.report.md', allowed, run, attempt)
    publish_asset(repo, info['id'], work / 'report.json', base + '.report.json', allowed, run, attempt)
    print('publication=pass videos=1 evidence=6 reports=2 normalized_names=true exact_labels=true', flush=True)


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
