# SPDX-License-Identifier: MPL-2.0
"""Source-bound battery continuation through the recursive service."""
from hashlib import sha256
from pathlib import Path
from .custody import unique_product, write_json


def run_battery(programme, manufacturer_source_path):
    from empirical_lawhood.domains.battery.battery_thermal_inquiry import science
    from empirical_lawhood.domains.battery.battery_thermal_inquiry import recursive_translation as drafts
    from empirical_lawhood.domains.battery.battery_thermal_inquiry.contracts import BatteryInquirySupply, QUESTION
    from empirical_lawhood.domains.battery.battery_thermal_inquiry.operation_bindings import BatteryInquiryAssessedInstance, BatteryInquiryNativeCensus, native_census
    from empirical_lawhood.api.recursive_authoring import load_authored_wave
    from empirical_lawhood.api.recursive_inquiry import preview_inquiry_successor
    from empirical_lawhood.science.inquiry.recursive_requirements import AssessmentDisposition

    source = programme.measured('battery.source-intake', lambda: _battery_source_intake(programme, manufacturer_source_path=manufacturer_source_path))
    draft = drafts.supply_draft(source)
    directory, products, result = programme.wave('battery-supply', draft, (source,))
    supplier = unique_product(products, BatteryInquirySupply)
    current = supplier
    recipients, censuses = [], []
    previous_decision = None
    for following_name in ('battery-use', 'battery-reuse', None):
        census_product = unique_product(products, BatteryInquiryNativeCensus)
        phase = 'supply' if type(current) is BatteryInquirySupply else current.assessment.instance.phase
        if census_product != native_census(current, phase):
            raise ValueError('battery actual current census differs from retained scientific product')
        censuses.append(census_product)
        programme.report['battery_native_censuses'] = [row.to_document() for row in censuses]
        programme.report['battery_procedure_assessment'] = supplier.check.to_document()
        programme.report['battery_instance_assessments'] = [row.assessment.to_document() for row in recipients]
        allocations = programme.measured(directory.name + '.cost-allocation', lambda: science.cost_allocations(
            supplier, tuple(row.assessment for row in recipients)))
        programme.report['battery_shared_cost_allocations'] = [row.to_document() for row in allocations]
        programme.report['battery_scientific_summary'] = {
            'current_phase': phase, 'current_disposition': current.disposition.value,
            'selected_model': supplier.check.selected_model,
            'conditional_sampled_numerical_scope': True, 'simulated_parameter_families': 1,
            'controller': 'EXPLICITLY_APPROXIMATE_SOURCE_CONSERVATIVE_HYBRID',
            'exact_pointwise_ideal_cccv_established': False,
            'physical_independent_units': 0, 'biological_independent_units': 0,
            'whole_time_physical_plating_degradation_and_global_optimality': 'UNEVALUABLE',
            'complete_total_cost_superiority': 'UNEVALUABLE',
            'formal_qualification_or_issue_authority': False,
            'shared_allocations_are_independent_trials': False,
        }
        programme.report['battery_native_accounting'] = {
            'observed_native_effect_entry_count': programme.report['native_contacts'],
            'retained_native_operation_attempts': sum(len(row.get('operational_census', ()))
                for row in programme.report.get('waves', {}).values()),
            'retained_attempt_receipts': sum(len(row.get('receipt_identities', {}))
                for row in programme.report.get('waves', {}).values()),
            'charging_forecast_provider_attempts': sum(row.native_provider_attempts for row in censuses),
            'charging_solve_step_subcalls': sum(row.backend_solve_calls for row in censuses),
            'charging_subcall_scope': censuses[0].backend_solve_scope,
            'charging_solve_counts_include_initial_state_algebraic_solvers': False,
            'initial_soc_soh_solve_calls': sum(row.initializer_solver_attempts for row in censuses),
            'initializer_scope': 'INITIAL_SOC_SOH_SOLVE_CALLS',
            'internal_consistent_initialization': 'WITHIN_EACH_MAIN_SUBSOLVE_EXPENSE_NOT_SEPARATELY_OBSERVED',
            'native_tier_transitions': sum(len(trace.transitions) for row in censuses for trace in row.traces),
            'initializer_cpu_wall_are_subwindows_of_trace_expense': True,
            'initializer_subwindows_are_additive_with_trace_expense': False,
            'charging_subwindows_are_additive_with_trace_expense': False,
            'recovery_contacts': 0,
        }
        # The saved domain outcome decides whether another native operation is
        # useful. Adverse/unevaluable observations remain actual STOP evidence.
        continue_science = following_name is not None and current.disposition is AssessmentDisposition.SATISFIED
        parent = successor = None
        if continue_science:
            _, retained_draft, _, _ = load_authored_wave(directory=directory, artifact_writer=programme.plane)
            parent = drafts.describe_contributions(retained_draft, products)[0]
            successor = programme.measured(following_name + '.preview', lambda: preview_inquiry_successor(
                supplier_directory=directory, artifact_writer=programme.plane))
            if successor is None:
                raise ValueError('admitted battery outcome lacks its exact registered subsequent inquiry')
        decision = programme.decision(directory.name, directory, result, endpoint=current.scope,
            question=QUESTION, next_draft=successor, next_manifest=parent, previous=previous_decision)
        if not continue_science:
            programme.report['battery_terminal'] = {'phase': phase, 'disposition': current.disposition.value,
                'action': 'STOP', 'remaining_selected_phases': (() if following_name is None else
                    ('use', 'reuse') if phase == 'supply' else ('reuse',)),
                'remaining_phases_status': 'NONATTEMPT'}
            return tuple(recipients)
        contribution, authenticated = programme.contribution(directory.name + '-contribution', directory)
        if authenticated != parent:
            raise ValueError('battery portable parent changed the committed actual inquiry intent')
        instance = (science.compatible_instance(supplier, 'use') if phase == 'supply' else
                    science.compatible_instance(supplier, 'reuse', prior_use=current.assessment))
        supplier_directory = directory
        directory, products, result = programme.wave(following_name, successor, (instance,), parent=parent,
            contribution=contribution, decision=decision, supplier_directory=supplier_directory)
        current = unique_product(products, BatteryInquiryAssessedInstance)
        if current.supplier != supplier or phase == 'use' and current.prior_use != recipients[-1].assessment:
            raise ValueError('battery recipient changed original supply or actual prior-use lineage')
        recipients.append(current)
        previous_decision = decision
    raise AssertionError('battery inquiry failed to retain its final STOP')


def _battery_source_intake(programme, *, manufacturer_source_path):
    """Retain original/native/protocol bytes using metadata, without native import."""
    from importlib.metadata import distribution
    from empirical_lawhood.domains.battery.battery_thermal_inquiry.contracts import BatteryInquirySource, PROTOCOL_SHA256, SOURCE_MEMBERS, SOURCE_VERSION
    source = BatteryInquirySource()
    target = programme.root / 'battery-source-originals'
    target.mkdir()
    register = []

    def retain(path, name, digest, size=None):
        if path.is_symlink() or not path.is_file():
            raise ValueError('selected battery source is missing or a link: ' + str(path))
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != digest or size is not None and len(raw) != size:
            raise ValueError('selected battery original source differs before native entry: ' + name)
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('xb') as stream:
            stream.write(raw)
        if destination.read_bytes() != raw:
            raise ValueError('retained battery original source differs: ' + name)
        register.append({'path': name, 'bytes': len(raw), 'sha256': digest, 'original_path': str(path)})

    retain(programme.project / 'programmes/energy/battery-charging/records/battery-thermal-inquiry-selection.json',
           'battery-thermal-inquiry-selection.json', PROTOCOL_SHA256)
    manufacturer = Path(manufacturer_source_path)
    retain(manufacturer,
           'm50-original.pdf', source.manufacturer_document_sha256, 576273)
    installed = distribution('pybamm')
    if installed.version != SOURCE_VERSION:
        raise ValueError('selected battery installed distribution version differs before native import')
    installed_root = Path(installed.locate_file('pybamm')).resolve(strict=True)
    for name, digest in SOURCE_MEMBERS:
        retain(installed_root / name, 'pybamm/' + name, digest)
    programme.report['battery_source_intake'] = {
        'source': source.to_document(), 'source_sha256': source.fingerprint(),
        'members': register, 'installed_native_source_members': len(SOURCE_MEMBERS),
        'manufacturer_original_url': 'https://www.lithiumelements.com/wp-content/uploads/2023/07/m50.pdf',
        'manufacturer_current_oem_approval': False, 'native_imports_or_contacts': 0,
    }
    write_json(target / 'source-intake-register.json', programme.report['battery_source_intake'])
    return source


def continuation(argv=None):
    from .continuation import run_continuation

    return run_continuation("battery", run_battery, "manufacturer-source", argv)
