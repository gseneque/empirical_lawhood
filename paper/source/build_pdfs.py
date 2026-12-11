#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Build the selected paper edition and submission output in external storage.

Use the supplied canonical Markdown, header and Lua filter without changing
selected canonical PDFs. Requires Pandoc, XeLaTeX, the declared fonts and PyMuPDF.
This command builds publication assets. It executes no scientific experiments.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import pymupdf
import yaml
from storage import add_storage_arguments, external_directory

BASE = Path(__file__).resolve().parents[1]
STEMS = ('manuscript', 'revision-and-evidence-notes')
ARCHIVE_PDF = 'evidence-archive-supplement.pdf'
PUBLIC_PDFS = ('manuscript.pdf', 'supplement.pdf', 'supplementary-derivations.pdf', ARCHIVE_PDF)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(path: Path, root: Path | None = None) -> dict:
    return {'path': path.relative_to(root).as_posix() if root else str(path.resolve()),
            'bytes': path.stat().st_size, 'sha256': digest(path)}


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, text=True, capture_output=True, **kwargs)
    if result.returncode:
        raise RuntimeError('Command failed: ' + ' '.join(command) + '\n'
                           + result.stdout[-12000:] + '\n' + result.stderr[-4000:])
    return result


def check_zenodo_record(source: Path, manifest: dict) -> None:
    """Keep the first deposit of this paper distinct from the October paper."""
    if manifest.get('zenodo_deposit') != 'new_record':
        raise ValueError('The 1.0.0 paper requires a new Zenodo record.')
    publication = yaml.safe_load((source / 'publication.yaml').read_bytes())
    october = json.loads((source.parent / 'editions/v0.60-deposit/zenodo-record.json').read_bytes())
    if publication.get('version-doi') in (october['doi'], october['conceptdoi']):
        raise ValueError('The October paper DOI cannot identify the new 1.0.0 paper.')


def revised_source(target, journal_source=None):
    public = BASE / 'v1.0.0'
    if target == 'journal':
        if journal_source is None:
            raise ValueError('Select the independent journal edition with --journal-source.')
        source = journal_source.resolve(strict=True)
        if source.is_relative_to(BASE.resolve()) and not source.is_relative_to(BASE.resolve() / 'private'):
            raise ValueError('Use paper/private/ or an external journal workspace for the independent edition.')
        kind, destination = 'journal', 'journal'
    else:
        if journal_source is not None:
            raise ValueError('--journal-source applies only to the private journal target.')
        source = public
        kind, destination = 'preprint', 'zenodo'
        if not (source / 'submission.json').is_file():
            raise ValueError('RC3 supplies the October preprint. The 1.0.0 preprint is scheduled for the final release.')
    manifest = json.loads((source / 'submission.json').read_bytes())
    outputs = ['manuscript.pdf', 'supplement.pdf'] if kind == 'journal' else list(PUBLIC_PDFS)
    if (manifest.get('edition') != '1.0.0' or manifest.get('kind') != kind
            or manifest.get('destinations') != {destination: outputs}):
        raise ValueError(f'The selected source does not declare an independent {kind} edition.')
    if kind == 'preprint':
        check_zenodo_record(source, manifest)
    return source, outputs


def review_figures(pandoc, source, documents):
    """Collect the local SVGs Pandoc actually reads, including reference-style images."""
    figures = set()

    def collect(node):
        if node.get('t') == 'Image':
            path = Path(node['c'][2][0])
            if path.parent == Path('figures') and path.suffix == '.svg':
                figures.add(source / path)
        return node

    for document in documents:
        ast = run([pandoc, '--from=markdown', '--to=json', document.name], cwd=source)
        json.loads(ast.stdout, object_hook=collect)
    return sorted(figures)


def render_review_figure(svg, pdf):
    import cairosvg

    with pymupdf.open(stream=cairosvg.svg2pdf(url=str(svg)), filetype='pdf') as document:
        # Cairo's creation date uses wall-clock time even with SOURCE_DATE_EPOCH.
        document.set_metadata({'creationDate': ''})
        document.save(pdf, no_new_id=True)
        document[0].get_pixmap(dpi=300).save(pdf.with_suffix('.png'))


def build_revised(args, scratch, output, source, selection):
    scratch.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SOURCE_DATE_EPOCH='1796342400', FORCE_SOURCE_DATE='1', TZ='UTC')
    public = args.target != 'journal'
    review = args.target == 'review'
    documents = [(source / name).with_suffix('.md') for name in selection if name != ARCHIVE_PDF]
    inputs = [source / 'submission.json', *documents, source / 'pdf.yaml']
    inputs.extend(sorted(source.glob('*.bib')))
    inputs.extend(sorted(source.glob('*.csl')))
    if (source / 'preprint.latex').is_file():
        inputs.append(source / 'preprint.latex')
    if (source / 'review-pdf.lua').is_file():
        inputs.append(source / 'review-pdf.lua')
    figure_outputs = []
    if public:
        archive = source / 'support' / ARCHIVE_PDF
        expected_archive = json.loads((source / 'submission.json').read_bytes())['historical_archive_sha256']
        if digest(archive) != expected_archive:
            raise ValueError('The historical archive differs from the selected original.')
        inputs.extend([source / 'publication.yaml', archive])
        figures = review_figures(args.pandoc, source, documents)
        inputs += [BASE / 'source/pdf-compatibility.tex', Path(__file__).resolve(), *figures]
    else:
        if (source / 'publication.yaml').is_file():
            inputs.append(source / 'publication.yaml')
        inputs += [BASE / 'source' / name for name in ('pdf_filter.lua', 'pdf-compatibility.tex')]
        inputs += sorted((source / 'figures').glob('*.pdf'))
        inputs += sorted((source / 'figures').glob('*.svg'))
    original_hashes = [digest(path) for path in inputs]
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        # Preserve the edition's relative links and shared filter paths.
        work = Path(directory) / 'paper/v1.0.0'
        work.mkdir(parents=True)
        for path in inputs:
            if path.parent == source:
                shutil.copy2(path, work / path.name)
        if public:
            for svg in figures:
                relative = svg.relative_to(source)
                local = work / relative
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(svg, local)
                render_review_figure(local, local.with_suffix('.pdf'))
                if review:
                    figure_outputs.extend((relative.with_suffix('.pdf'), relative.with_suffix('.png')))
        elif (source / 'figures').is_dir():
            shutil.copytree(source / 'figures', work / 'figures')
        shutil.copytree(BASE / 'source', work.parent / 'source',
                        ignore=shutil.ignore_patterns('__pycache__', 'tests', 'tex'))
        if review and figures:
            captions = Path('figures/figure-captions.md')
            run([args.pandoc, '--from=markdown', '--to=markdown', '--wrap=none',
                 '--lua-filter=review-pdf.lua', '--metadata=figure-captions-only:true',
                 'manuscript.md', '-o', str(work / captions)], cwd=work)
            figure_outputs.append(captions)
        for doc in documents:
            run([args.pandoc, '--defaults', 'pdf.yaml', '--pdf-engine', args.engine,
                 doc.name, '-o', str(work / doc.with_suffix('.pdf').name)],
                cwd=work, env=env)
        if public:
            shutil.copyfile(archive, work / ARCHIVE_PDF)
        if [digest(path) for path in inputs] != original_hashes:
            raise ValueError('A publication input changed while the preprint was building.')
        for name in selection:
            if name == ARCHIVE_PDF:
                shutil.copyfile(work / name, output / name)
                continue
            # Pandoc can rewrite the PDF identifier when resolving media extracted in a
            # randomly named temporary directory. Bind it to the selected build inputs.
            with pymupdf.open(work / name) as original:
                # MuPDF changes trailer keys on a conventional xref table. Normalize
                # TeX's xref stream first so the updated ID survives serialization.
                normalized = original.tobytes(no_new_id=True)
            with pymupdf.open(stream=normalized, filetype="pdf") as document:
                file_id = hashlib.sha256((name + "".join(original_hashes)).encode()).hexdigest()[:32]
                document.xref_set_key(-1, "ID", f"[<{file_id}><{file_id}>]")
                document.save(output / name, no_new_id=True)
        for asset in figure_outputs:
            (output / asset).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(work / asset, output / asset)
    report = dict(edition=args.edition, target=args.target,
                  pandoc=run([args.pandoc, '--version']).stdout.splitlines()[0],
                  engine=run([args.engine, '--version']).stdout.splitlines()[0],
                  date_epoch=env['SOURCE_DATE_EPOCH'],
                  inputs=[identity(path, BASE if path.is_relative_to(BASE) else source) for path in inputs],
                  outputs=[identity(output / name, output) for name in [*selection, *figure_outputs]])
    if public:
        report['figure_renderer'] = 'CairoSVG ' + importlib.metadata.version('CairoSVG')
    (output / 'build-manifest.json').write_text(json.dumps(report, indent=2) + chr(10))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--scratch-dir', type=Path, required=True)
    parser.add_argument('--pandoc', default=shutil.which('pandoc'))
    parser.add_argument('--edition', choices=('0.60', '1.0.0'), default='0.60')
    parser.add_argument('--target', choices=('preprint', 'zenodo', 'journal', 'review'), default='preprint',
                        help='The 1.0.0 Zenodo and review targets produce the same four public PDFs. '
                             'Review also exports the figures and captions.')
    parser.add_argument('--journal-source', type=Path, help='Separate private journal source directory.')
    parser.add_argument('--engine')
    add_storage_arguments(parser)
    args = parser.parse_args()
    if args.edition == '1.0.0':
        try:
            source, selection = revised_source(args.target, args.journal_source)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    elif args.journal_source is not None or args.target in ('journal', 'review'):
        parser.error('The journal and review targets require the revised edition builder.')
    if not args.pandoc:
        import pypandoc
        args.pandoc = pypandoc.get_pandoc_path()
    engine_name = 'xelatex' if args.edition == '0.60' else 'pdflatex'
    args.engine = args.engine or shutil.which(engine_name)
    if not args.engine:
        parser.error(f'Supply the installed {engine_name} executable with --engine.')
    for label, executable in (('Pandoc', args.pandoc), (engine_name, args.engine)):
        if not Path(executable).is_file():
            parser.error(f'{label} executable is absent: {executable}')
    scratch = external_directory(args.scratch_dir, args, parser)
    output = external_directory(args.output_dir, args, parser)
    if output == scratch or output in scratch.parents or scratch in output.parents:
        parser.error('Use separate output and scratch directories.')
    if output.exists() and any(output.iterdir()):
        parser.error('Use a new empty output directory. Keep earlier evidence.')
    if args.edition == '1.0.0':
        build_revised(args, scratch, output, source, selection)
        return
    selected = json.loads((BASE/'source/canonical-inputs.json').read_text())
    input_hashes = {r['path']: r['sha256'] for r in selected['files']}
    preservation = json.loads((BASE/'source/source-preservation.json').read_text())
    for stem in STEMS:
        input_hashes[stem+'.pdf'] = preservation['documents'][stem+'.pdf']['public_sha256']
    for rel, expected in input_hashes.items():
        if digest(BASE/rel) != expected:
            parser.error(f'Canonical input identity differs: {rel}')
    scratch.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    tex_root = output/'source/tex'
    tex_root.mkdir(parents=True)
    reports = {}
    commands = []
    actual_dependencies = {}
    font_patterns = ('Linux Libertine O', 'DejaVu Sans', 'DejaVu Sans Mono')
    font_records = []
    fontconfig = shutil.which('fc-match')
    if not fontconfig:
        parser.error('Fontconfig fc-match is required to check the declared fonts.')
    for pattern in font_patterns:
        answer = run([fontconfig, '-f', '%{family}\n%{file}\n', pattern]).stdout.splitlines()
        if len(answer) < 2 or pattern not in [name.strip() for name in answer[0].split(',')]:
            parser.error(f'Declared font is absent or substituted: {pattern}')
        font_records.append({'requested_family':pattern, 'matched_family':answer[0],
                             **identity(Path(answer[1]))})
    for path in (BASE/'source/preamble.tex', BASE/'source/pdf_filter.lua', BASE/'source/pdf-compatibility.tex'):
        actual_dependencies[str(path.resolve())] = identity(path)
    with tempfile.TemporaryDirectory(prefix='el_publication_', dir=scratch) as directory:
        work = Path(directory)
        # Compile from copied inputs so supplied Lua image paths resolve externally.
        for record in selected['files']:
            source = BASE/record['path']
            dest = work/record['path']
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        shutil.copyfile(BASE/'source/pdf-compatibility.tex', work/'source/pdf-compatibility.tex')
        for stem in STEMS:
            tex = tex_root/(stem+'.tex')
            command = [args.pandoc, str(work/(stem+'.md')), '-s', '--from=markdown',
                       '--to=latex', '--number-sections',
                       '--lua-filter='+str(work/'source/pdf_filter.lua'),
                       '-V', 'documentclass=article', '-V', 'fontsize=11pt',
                       '-V', 'papersize=a4',
                       '-V', 'geometry=left=22mm,right=22mm,top=22mm,bottom=22mm,headsep=6mm',
                       '-V', 'mainfont=Linux Libertine O',
                       '-V', 'sansfont=DejaVu Sans', '-V', 'monofont=DejaVu Sans Mono',
                       '-V', 'monofontoptions=Scale=0.78',
                       '-V', 'mathfont=latinmodern-math.otf', '-V', 'linestretch=1.015',
                       '-V', 'colorlinks=false',
                       '--include-in-header='+str(work/'source/preamble.tex'),
                       '--include-in-header='+str(work/'source/pdf-compatibility.tex'), '-o', str(tex)]
            if stem == 'revision-and-evidence-notes':
                command.insert(-2, '--include-in-header='+str(work/'source/evidence_metadata.tex'))
            commands.append(command)
            run(command, cwd=work)
            generated = tex.read_text()
            # Preserve the supplied edition's generated navigation; no old
            # v0.10 bookmark correction is transferred to a new derivative.
            count = 0
            console = []
            for _ in range(3):
                command = [args.engine, '-interaction=nonstopmode', '-halt-on-error',
                           '-recorder', '-output-directory='+str(work), str(tex)]
                commands.append(command)
                result = run(command, cwd=work)
                console.append(result.stdout+'\n'+result.stderr)
            (output/(stem+'.console.txt')).write_text('\n'.join(console))
            for suffix in ('.log', '.fls'):
                shutil.copyfile(work/(stem+suffix), output/(stem+suffix))
            shutil.copyfile(work/(stem+'.pdf'), output/(stem+'.pdf'))
            for line in (work/(stem+'.fls')).read_text(errors='replace').splitlines():
                if line.startswith('INPUT '):
                    dep = Path(line[6:])
                    dep = dep if dep.is_absolute() else work/dep
                    if dep.is_file():
                        actual_dependencies[str(dep.resolve())] = identity(dep)
            log = (output/(stem+'.log')).read_text(errors='replace')
            with pymupdf.open(output/(stem+'.pdf')) as doc:
                reports[stem] = {'pages':len(doc), 'metadata':doc.metadata,
                    'warnings':[line for line in log.splitlines() if any(t in line for t in
                        ('Overfull', 'Missing character', 'LaTeX Warning', 'Package hyperref Warning'))],
                    'unnumbered_heading_destinations_added':count,
                    'scientific_source_sha256':digest(BASE/(stem+'.md')),
                    'generated_tex_before_navigation_patch_sha256':hashlib.sha256(generated.encode()).hexdigest(),
                    'generated_tex_after_navigation_patch_sha256':digest(tex),
                    'navigation_patch_scope':'No navigation edits; current original supplied recipe inputs. New derivative needs its own review.',
                    'selected_canonical_pdf_sha256':digest(BASE/(stem+'.pdf')),
                    'rebuilt_derivative_sha256':digest(output/(stem+'.pdf')),
                    'visual_review':'REQUIRED_FOR_THIS_NEW_DERIVATIVE'}
            print(f'Built optional {stem}.pdf: {reports[stem]["pages"]} pages. '
                  f'{len(reports[stem]["warnings"])} warnings', flush=True)
    for rel, expected in input_hashes.items():
        if digest(BASE/rel) != expected:
            raise RuntimeError(f'Canonical input changed during external build: {rel}')
    (output/'pdf-build-report.json').write_text(json.dumps(reports,indent=2)+'\n')
    repository = BASE.parent
    tools = {}
    for label, executable in (('pandoc',args.pandoc), ('xelatex',args.engine), ('fc-match',fontconfig)):
        path = Path(executable).resolve()
        version = run([str(path),'--version'])
        tools[label] = {**identity(path), 'version':(version.stdout or version.stderr).splitlines()[0]}
    source = {'git_head':run(['git','rev-parse','HEAD'],cwd=repository).stdout.strip(),
              'working_tree_clean':not bool(run(['git','status','--porcelain'],cwd=repository).stdout.strip()),
              'scope':'Observed owner inputs. Separate final source selection required.'}
    environment = {key:os.environ.get(key) for key in ('TEXMFHOME','TEXMFVAR','TEXMFCACHE','TEXINPUTS','FONTCONFIG_FILE','FONTCONFIG_PATH')}
    manifest = {'edition':'0.60', 'scope':'Optional publication derivatives. No native acquisition, fit, bootstrap, adjudication or selected canonical PDF replacement.',
                'source':source, 'python':{'executable':sys.executable,'version':platform.python_version()},
                'packages':{'PyMuPDF':importlib.metadata.version('PyMuPDF')},
                'tools':tools, 'fontconfig_matches':font_records, 'environment':environment,
                'commands':commands, 'inputs':[identity(BASE/r,BASE) for r in sorted(input_hashes)],
                'owner_inputs':[identity(BASE/'source'/n,BASE) for n in ('build_pdfs.py','storage.py','canonical-inputs.json','source-preservation.json','pdf-compatibility.tex')],
                'project_inputs':[identity(repository/n) for n in ('pyproject.toml','uv.lock')],
                'actual_tex_inputs':list(actual_dependencies.values()),
                'outputs':[identity(p,output) for p in sorted(output.rglob('*')) if p.is_file()]}
    (output/'build-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__ == '__main__':
    main()
