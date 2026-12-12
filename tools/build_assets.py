#!/usr/bin/env python3
"""
Asset pipeline with its validation gate: builds the app's anatomy packs, audits them, and installs them
into Assets/Anatomy only when every audit passes.

  python3 tools/build_assets.py --python .venv/bin/python --zanatomy za/Z-Anatomy/Startup.blend \\
      --head build/head --body build/body --work build/pipeline
  python3 tools/build_assets.py --audit-only Assets/Anatomy          # the gate alone, on a pack folder

Stages (--stages, comma separated; default all):
  model     build_model.py: the anatomical model and the sculpted athlete -> <work>/full, <work>/athlete
            (needs --zanatomy, --head)
  skin      the pack in <work>/pack: the anatomical model as built, and make_skin.py's athlete (skin,
            cutaway patches, head; needs --head, --body: make_head.py / make_body.py outputs, see README)
  pose      repose.py: the athlete's relaxed standing pose (skin, muscles and bones move together)
  annotate  annotate_cover.py on both packs: what covers each muscle, the skin over each structure
  textures  harmonize_face.py + skin_maps.py from the baked textures (--bake): the face matched to the
            body, occlusion, colour variation and roughness from the final geometry
  audit     the gate (below)
  install   copies the packs into Assets/Anatomy and the tap fixtures into tools/validate/fixtures
            (never touches Assets/Fallback); skipped when the gate fails
The baked textures themselves (render_photo.py --bake) are not rebuilt here: they follow the skin's UVs,
which these stages keep.

The gate, every check over every muscle and connective structure of both packs:
  geometry    audit_catalog.py: curated spec (reference/muscle_attachments.json): attachments,
              body region, group, training target; id suffix / side / centroid; left-right mirror;
              against the source atlas: bone contacts, tap territory, interpenetration; skin patches
  priority    validate_anatomy.py: the detailed spec of the most-used muscles (order, cover, overlap)
  app         tools/validate/app_audit.cjs in the web app: the selection highlight is the selected
              mesh, the sheet shows its name and side, a tap on it selects it, its cutaway shows it;
              writes the taps as rays for the iOS replay
  ios         swift test (Packages/BodyXCore AssetValidationTests): pack/catalog agreement, sides,
              mirrors, groups/targets, cutaway planner (same patches as the web), step-aside, and the
              web taps replayed through the iOS picker. Needs a Swift toolchain (--swift or PATH)
Writes <work>/audit/summary.json and exits 1 when any check fails.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE = os.path.join(REPO, 'tools', 'anatomy-pipeline')
PACK_FILES = {'athlete': ('body_athlete.bxm', 'catalog_athlete.json'), 'anatomical': ('body.bxm', 'catalog.json')}

ap = argparse.ArgumentParser(description=__doc__.split('\n')[1], formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--python', default=sys.executable, help="Python with Blender's bpy module, numpy and scipy")
ap.add_argument('--zanatomy', help='Z-Anatomy Startup.blend')
ap.add_argument('--head', help='make_head.py output folder')
ap.add_argument('--body', help='make_body.py output folder')
ap.add_argument('--model-head', help='head folder build_model.py fits the athlete\'s neck to (default --head)')
ap.add_argument('--work', default=os.path.join(REPO, 'build', 'pipeline'))
ap.add_argument('--stages', default='model,skin,pose,annotate,textures,audit,install')
ap.add_argument('--bake', help='folder with the baked character textures (render_photo.py --bake): skin_ and face_ '
                'albedo / roughness; the textures stage derives the installed ones from these')
ap.add_argument('--audit-only', metavar='PACK_DIR', help='only run the gate on a folder holding both packs')
ap.add_argument('--node-modules', default=os.environ.get('BODYX_NODE_MODULES', os.path.join(REPO, 'node_modules')),
                help='node_modules with playwright and three (for the web app audit)')
ap.add_argument('--swift', default=shutil.which('swift'), help='swift executable (iOS validation)')
ap.add_argument('--skip', default='', help='gate checks to skip: geometry,priority,app,ios')
ap.add_argument('--app-only', help='regex: limit the web app audit to these ids (a quick run)')
args = ap.parse_args()

log_lines = []


def say(msg):
    line = '[%s] %s' % (time.strftime('%H:%M:%S'), msg)
    print(line, flush=True)
    log_lines.append(line)


def run(cmd, log, env=None, cwd=REPO):
    """Runs a step, its output to a log file; returns the exit code."""
    say('$ ' + ' '.join(cmd))
    t0 = time.time()
    with open(log, 'w') as f:
        code = subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=cwd, env={**os.environ, **(env or {})})
    say('  exit %d in %.0f s (log %s)' % (code, time.time() - t0, log))
    return code


def tail(log, n=12):
    with open(log) as f:
        return ''.join(f.readlines()[-n:])


work = os.path.abspath(args.work)
os.makedirs(work, exist_ok=True)
stages = set(args.stages.split(','))
if args.audit_only:
    stages = {'audit'}
    stage_dir = os.path.abspath(args.audit_only)
else:
    stage_dir = os.path.join(work, 'pack')
os.makedirs(stage_dir, exist_ok=True)
py = [args.python]

# ---------------------------------------------------------------- build
if 'model' in stages:
    if not (args.zanatomy and args.head):
        sys.exit('model stage needs --zanatomy and --head')
    for name, extra in (('full', []), ('athlete', ['--variant', 'athlete', '--head', args.model_head or args.head])):
        if run(py + [os.path.join(PIPE, 'build_model.py'), '--', args.zanatomy, os.path.join(work, name)] + extra,
               os.path.join(work, 'model_%s.log' % name)):
            sys.exit('build_model.py (%s) failed' % name)
if 'skin' in stages:
    if not (args.head and args.body):
        sys.exit('skin stage needs --head and --body')
    # the pack: the anatomical model as built, the athlete through make_skin
    shutil.copy(os.path.join(work, 'full', 'body.bxm'), os.path.join(stage_dir, 'body.bxm'))
    shutil.copy(os.path.join(work, 'full', 'catalog.json'), os.path.join(stage_dir, 'catalog.json'))
    if run(py + [os.path.join(PIPE, 'make_skin.py'), '--', os.path.join(work, 'athlete', 'body.bxm'),
                 os.path.join(work, 'athlete', 'catalog.json'), os.path.join(REPO, 'Content', 'content.json'),
                 args.head, stage_dir, '--body', args.body], os.path.join(work, 'skin.log')):
        sys.exit('make_skin.py failed')
if 'pose' in stages:
    # the athlete stands relaxed (arms in, palms toward the thighs); everything in the pack moves together
    if run(py + [os.path.join(PIPE, 'repose.py'), '--', stage_dir, stage_dir], os.path.join(work, 'pose.log')):
        sys.exit('repose.py failed')
if 'annotate' in stages:
    for model, (bxm, cat) in PACK_FILES.items():
        if run(py + [os.path.join(PIPE, 'annotate_cover.py'), '--', os.path.join(stage_dir, bxm), os.path.join(stage_dir, cat)],
               os.path.join(work, 'annotate_%s.log' % model)):
            sys.exit('annotate_cover.py (%s) failed' % model)
TEXTURES = ('skin_albedo.jpg', 'skin_roughness.jpg', 'face_albedo.jpg', 'face_roughness.jpg')
if 'textures' in stages:
    if not (args.bake and args.head and args.body):
        sys.exit('textures stage needs --bake, --head and --body')
    tex_in = os.path.join(work, 'tex_in')
    os.makedirs(tex_in, exist_ok=True)
    for f in ('skin_albedo.jpg', 'skin_roughness.jpg', 'face_roughness.jpg'):
        shutil.copy(os.path.join(args.bake, f), os.path.join(tex_in, f))
    # the face de-lit and matched to the body; then occlusion, variation and roughness from the final geometry
    if run(py + [os.path.join(REPO, 'tools', 'render', 'harmonize_face.py'), os.path.join(args.bake, 'face_albedo.jpg'),
                 os.path.join(args.bake, 'skin_albedo.jpg'), args.head, args.body, os.path.join(tex_in, 'face_albedo.jpg')],
           os.path.join(work, 'harmonize_face.log')):
        sys.exit('harmonize_face.py failed')
    if run(py + [os.path.join(REPO, 'tools', 'render', 'skin_maps.py'), '--', stage_dir, tex_in, stage_dir],
           os.path.join(work, 'skin_maps.log')):
        sys.exit('skin_maps.py failed')

# ---------------------------------------------------------------- the gate
results = {}
if 'audit' in stages:
    audit = os.path.join(work, 'audit')
    os.makedirs(audit, exist_ok=True)
    skip = set(filter(None, args.skip.split(',')))
    for model in PACK_FILES:
        for f in PACK_FILES[model]:
            if not os.path.exists(os.path.join(stage_dir, f)):
                sys.exit('missing %s in %s' % (f, stage_dir))
    p = {m: [os.path.join(stage_dir, f) for f in PACK_FILES[m]] for m in PACK_FILES}
    content = os.path.join(REPO, 'Content', 'content.json')

    if 'geometry' not in skip:
        results['geometry_anatomical'] = run(py + [os.path.join(PIPE, 'audit_catalog.py'), '--'] + p['anatomical'] + [
            '--content', content, '--out', os.path.join(audit, 'geometry_anatomical.json')], os.path.join(audit, 'geometry_anatomical.log'))
        results['geometry_athlete'] = run(py + [os.path.join(PIPE, 'audit_catalog.py'), '--'] + p['athlete'] + [
            '--content', content, '--reference', p['anatomical'][0], '--reference-catalog', p['anatomical'][1], '--lift',
            '--out', os.path.join(audit, 'geometry_athlete.json')], os.path.join(audit, 'geometry_athlete.log'))
    if 'priority' not in skip:
        for m in PACK_FILES:
            ref = ['--reference', p['anatomical'][0], '--reference-catalog', p['anatomical'][1]] if m == 'athlete' else []
            results['priority_' + m] = run(py + [os.path.join(PIPE, 'validate_anatomy.py'), '--'] + p[m] + ref + [
                '--out', os.path.join(audit, 'priority_%s.json' % m)], os.path.join(audit, 'priority_%s.log' % m))
    if 'app' not in skip:
        node = shutil.which('node')
        if not node:
            say('app audit: node not found -- FAILING the gate (pass --skip app to run without it)')
            results['app'] = 1
        else:
            for m in PACK_FILES:
                cmd = [node, os.path.join(REPO, 'tools', 'validate', 'app_audit.cjs'), '--assets', stage_dir, '--model', m,
                       '--tissues', 'muscle,connective', '--modules', args.node_modules,
                       '--out', os.path.join(audit, 'app_%s.json' % m), '--rays', os.path.join(audit, 'tap_rays_%s.json' % m)]
                if args.app_only:
                    cmd += ['--only', args.app_only]
                results['app_' + m] = run(cmd, os.path.join(audit, 'app_%s.log' % m))
    if 'ios' not in skip:
        if not args.swift:
            say('ios validation: no Swift toolchain -- FAILING the gate (pass --swift, or --skip ios)')
            results['ios'] = 1
        else:
            fixtures = audit if 'app' not in skip else os.path.join(REPO, 'tools', 'validate', 'fixtures')
            results['ios'] = run([args.swift, 'test', '--package-path', os.path.join(REPO, 'Packages', 'BodyXCore')],
                                 os.path.join(audit, 'ios.log'), env={'BODYX_ASSETS': stage_dir, 'BODYX_FIXTURES': fixtures})
    failed = sorted(k for k, v in results.items() if v)
    say('gate: %d checks, %s' % (len(results), 'all passed' if not failed else 'FAILED: ' + ', '.join(failed)))
    for k in failed:
        log = os.path.join(audit, (k if k != 'ios' else 'ios') + '.log')
        if os.path.exists(log):
            print('---- %s (last lines of %s)\n%s' % (k, log, tail(log)))
    json.dump({'pack': stage_dir, 'results': results, 'failed': failed, 'log': log_lines},
              open(os.path.join(audit, 'summary.json'), 'w'), indent=1)
    if failed:
        sys.exit(1)

# ---------------------------------------------------------------- install
if 'install' in stages and not args.audit_only:
    if 'audit' not in stages:
        sys.exit('install needs the audit stage in the same run')
    dest = os.path.join(REPO, 'Assets', 'Anatomy')
    for m in PACK_FILES:
        for f in PACK_FILES[m]:
            shutil.copy(os.path.join(stage_dir, f), os.path.join(dest, f))
    for f in TEXTURES:
        if os.path.exists(os.path.join(stage_dir, f)):
            shutil.copy(os.path.join(stage_dir, f), os.path.join(dest, f))
    fx = os.path.join(REPO, 'tools', 'validate', 'fixtures')
    os.makedirs(fx, exist_ok=True)
    for m in PACK_FILES:
        src = os.path.join(work, 'audit', 'tap_rays_%s.json' % m)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(fx, 'tap_rays_%s.json' % m))
    say('installed into %s' % dest)
