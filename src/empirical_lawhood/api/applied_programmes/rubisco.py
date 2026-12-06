# SPDX-License-Identifier: MPL-2.0
"""Source-bound rubisco continuation through the recursive service."""
from hashlib import sha256
from .custody import unique_product


def run_rubisco(programme, source_directory):
    from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry import science as portfolio
    from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry import recursive_translation as portfolio_drafts
    from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.source_manifest import INITIAL_CANDIDATE_IDS, SOURCE_MANIFEST
    from empirical_lawhood.api.recursive_authoring import load_authored_wave
    from empirical_lawhood.api.recursive_inquiry import preview_inquiry_successor

    def source_intake():
        sources = {}
        target = programme.root / 'portfolio-source-originals'
        target.mkdir()
        for source_id, filename, size, digest in SOURCE_MANIFEST:
            path = source_directory / source_id / filename
            if path.is_symlink():
                raise ValueError('selected original source path is a link')
            raw = path.read_bytes()
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError('selected original source changed: ' + source_id)
            with (target / (source_id + '-' + filename)).open('xb') as stream:
                stream.write(raw)
            sources[source_id] = raw
        return portfolio.source_audit_from_bytes(sources, candidate_ids=INITIAL_CANDIDATE_IDS)

    from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.challenge import YAMORI_BYTES, YAMORI_SHA256

    def new_primary_intake():
        path = source_directory / 'yamori2026-primary.xml'
        raw = path.read_bytes()
        if path.is_symlink() or len(raw) != YAMORI_BYTES or sha256(raw).hexdigest() != YAMORI_SHA256:
            raise ValueError('newly admitted primary-source bytes differ before scientific entry')
        with (programme.root / 'yamori2026-primary.xml').open('xb') as stream:
            stream.write(raw)
        return raw

    yamori = programme.measured('five-finalists.new-primary-intake', new_primary_intake)
    source = programme.measured('portfolio.source-intake', source_intake)
    supplier_draft = portfolio_drafts.supply_draft(source)
    supply_dir, products, result = programme.wave('portfolio-supply', supplier_draft, (source,))
    supplier = unique_product(products, portfolio.PortfolioSupply)
    _, retained_draft, _, _ = load_authored_wave(directory=supply_dir, artifact_writer=programme.plane)
    parent = portfolio_drafts.describe_contributions(retained_draft, products)[0]
    successor = programme.measured('portfolio.preview-successor', lambda: preview_inquiry_successor(
        supplier_directory=supply_dir, artifact_writer=programme.plane))
    decision = programme.decision('portfolio-supply', supply_dir, result, endpoint=supplier.scope,
        question=portfolio.QUESTION, next_draft=successor, next_manifest=parent)
    contribution, authenticated = programme.contribution('portfolio-contribution', supply_dir)
    if authenticated != parent:
        raise ValueError('portable export changed the prior committed actual contribution')
    instance = portfolio.authentic_candidate(supplier)
    use_dir, products, result = programme.wave('portfolio-use', successor, (instance,), parent=parent,
        contribution=contribution, decision=decision, supplier_directory=supply_dir)
    assessment = unique_product(products, portfolio.PortfolioAssessment)
    programme.report['portfolio_assessment'] = assessment.to_document()
    programme.decision('portfolio-use', use_dir, result, endpoint=assessment.scope,
        question='What exact candidate frontier and supported model-use scope follow from the independently checked portfolio?',
        previous=decision)
    kinetic_products = run_rubisco_cycle(programme, source, source_directory)
    from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.challenge import challenge_finalists
    challenge = programme.measured('five-finalists.source-and-mechanism-challenge', lambda: challenge_finalists(
        supplier, assessment, kinetic_products, yamori))
    with (programme.root / 'finalist-challenge.json').open('xb') as stream:
        stream.write(challenge.canonical_bytes())
    programme.report['finalist_challenge'] = challenge.to_document()
    if programme.report['native_contacts'] != 0:
        raise ValueError('selected pure Rubisco continuation unexpectedly contacted a native provider')


def run_rubisco_cycle(programme, macro_source, source_directory):
    from empirical_lawhood.domains.rubisco.rubisco_cycle_constraints import contracts as cycle
    from empirical_lawhood.domains.rubisco.rubisco_cycle_constraints import recursive_translation as drafts
    from empirical_lawhood.api.recursive_authoring import load_authored_wave
    from empirical_lawhood.api.recursive_inquiry import preview_inquiry_successor

    def source_intake():
        target = programme.root / 'cycle-source-originals'
        target.mkdir()
        raw_sources = {}
        for name, size, digest in cycle.SOURCE_MEMBERS:
            path = source_directory / name
            raw = path.read_bytes()
            if path.is_symlink() or len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError('selected mechanism original bytes changed before scientific entry')
            with (target / name).open('xb') as stream:
                stream.write(raw)
            raw_sources[name] = raw
        return cycle.source_audit_from_bytes(raw_sources)

    mechanism = programme.measured('cycle.source-intake', source_intake)
    first = drafts.instance_from_source(macro_source, instance_id='instance.rubisco-cycle.first-use',
        candidate_ids=('gp.wt', 'wilson2017-row17'))
    second = drafts.instance_from_source(macro_source, instance_id='instance.rubisco-cycle.subsequent-use',
        candidate_ids=('nt.a369.t391i', 'potato.ps3', 'potato.pst'))
    initial = drafts.supply_draft(mechanism, successor=first, reuse_successor=second)
    directory, products, result = programme.wave('cycle-supply', initial, (mechanism,))
    product = unique_product(products, cycle.CycleSupply)
    programme.report['cycle_procedure_assessment'] = product.check.to_document()
    previous_decision = None
    use_products = []
    for name, instance in (('cycle-use', first), ('cycle-reuse', second)):
        _, retained_draft, _, _ = load_authored_wave(directory=directory, artifact_writer=programme.plane)
        parent = drafts.describe_contributions(retained_draft, products)[0]
        successor = programme.measured(name + '.preview', lambda: preview_inquiry_successor(
            supplier_directory=directory, artifact_writer=programme.plane))
        decision = programme.decision(directory.name, directory, result, endpoint=product.scope,
            question=cycle.QUESTION, next_draft=successor, next_manifest=parent, previous=previous_decision)
        contribution, authenticated = programme.contribution(directory.name + '-contribution', directory)
        if authenticated != parent:
            raise ValueError('cycle portable parent changed the already committed actual inquiry intent')
        supplier_directory = directory
        directory, products, result = programme.wave(name, successor, (macro_source, instance), parent=parent,
            contribution=contribution, decision=decision, supplier_directory=supplier_directory)
        product = unique_product(products, cycle.CycleUseProduct)
        use_products.append(product)
        previous_decision = decision
    programme.report['cycle_uses'] = [product.to_document() for product in use_products]
    programme.decision('cycle-reuse', directory, result, endpoint=product.scope,
        question='Which release-only mechanism claims are excluded at the assessed scope, and what exact candidate evidence remains missing?',
        previous=previous_decision)
    return tuple(use_products)


def continuation(argv=None):
    from .continuation import run_continuation

    return run_continuation("rubisco", run_rubisco, "source-directory", argv)
