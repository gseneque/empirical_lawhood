# SPDX-License-Identifier: MPL-2.0
"""Prepare source-bound assay evidence and present retained boundary findings."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from empirical_lawhood.domains.rubisco.rubisco_boundary import design,experiment
from empirical_lawhood.domains.rubisco.rubisco_boundary.records import (
    MAX_BYTES,NAMESPACE,PROTOCOL_ID,BoundaryScope,BoundaryObservation,BoundaryEvidence,
    BoundarySpecification,BoundaryForecast,BoundaryAssessment,encoded,decoded,
)
from empirical_lawhood.domains.rubisco.rubisco_boundary.science import prediction_config,validate_prefix
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.records.status import OperationalStatus
from empirical_lawhood.design.experiment_inputs import ExperimentInputBinding,ExperimentInputSelection


def unique_fields(pairs):
    values=dict(pairs)
    if len(values)!=len(pairs):raise ValueError('duplicate boundary input field')
    return values


def evidence_from_definition(raw):
    text=raw.decode('utf-8')
    source=json.loads(text,object_pairs_hook=unique_fields)
    if set(source)!={'schema','scope','model','tolerances','units'} or source['schema']!='rubisco-boundary.definition.v1':
        raise ValueError('unsupported boundary definition')
    scope=BoundaryScope(**source['scope'])
    rows=tuple(BoundaryObservation(row['unit_id'],encoded(row['prefix']),encoded(row['outcome'])) for row in sorted(source['units'],key=lambda r:r['unit_id']))
    for row in source['units']:validate_prefix(row['prefix'],source['model'])
    digest=sha256(raw).hexdigest()
    return BoundaryEvidence('rubisco-boundary.evidence.'+digest,scope,tuple(r.unit_id for r in rows),rows,
        encoded(source['model']),text,digest),encoded(source['tolerances'])


def create_inputs(*,definition_path,project_root,output_directory):
    from empirical_lawhood.api.recursive_authoring import implementation_binding
    destination=Path(output_directory).absolute()
    if destination.exists():raise FileExistsError('boundary input destination already exists')
    raw=read_bounded_bytes(Path(definition_path),maximum_bytes=MAX_BYTES)
    evidence,tolerances=evidence_from_definition(raw)
    specification=BoundarySpecification('specification.'+NAMESPACE+'.'+evidence.fingerprint(),evidence.identity,
        evidence.scope,evidence.independent_unit_ids,tolerances)
    experiment.bind_inputs(specification,{'evidence':evidence})
    data=evidence.canonical_bytes()
    if len(data) > MAX_BYTES:raise ValueError("complete canonical boundary evidence exceeds the selected 64 MiB profile")
    sources=ExperimentInputSelection('inputs.'+NAMESPACE+'.'+specification.fingerprint(),PROTOCOL_ID,
        (ExperimentInputBinding('evidence',evidence.identity,'evidence.json',len(data)),))
    payloads={'definition.json':raw,'evidence.json':data,'specification.json':specification.canonical_bytes(),
        'sources.json':sources.canonical_bytes(),'source-snapshot.json':implementation_binding(project_root).canonical_bytes()}
    destination.mkdir(parents=True,exist_ok=False)
    for name,payload in payloads.items():(destination/name).write_bytes(payload)
    return specification


def read_result(*,directory,artifact_writer,specification,instance,payloads,report,products,draft,plan,allow_partial=False):
    if type(specification) is not BoundarySpecification or instance.specification!=specification.identity:
        raise PermissionError('boundary read substitutes its original specification')
    base={'namespace':NAMESPACE,'assigned_units':len(specification.independent_unit_ids),
        'independent_unit_ids':specification.independent_unit_ids,'qualification':'NOT_ESTABLISHED',
        'evidence_scope':'SUPPLIED_EVIDENCE_ANALYSIS','scientific_reconstruction_performed':False,'native_acquisition_performed':False}
    if allow_partial or report.get('typed_product_validation')=='DEFERRED':return {**base,'scientific_completion':'DEFERRED'}
    name='experiment-source-'+sha256(specification.evidence.object_id.encode()).hexdigest()+'.json'
    evidence=decode_canonical_bytes(payloads[name],BoundaryEvidence,maximum_bytes=MAX_BYTES)
    experiment.bind_inputs(specification,{'evidence':evidence})
    config=design.config_for(specification,evidence)
    selected=(config,prediction_config(config))
    if {t.task_id for t in plan.tasks}!={c.node_id for c in selected} or report.get('run_id')!=plan.source_plan.object_id:
        raise PermissionError('boundary read changes original run or task census')
    found={}
    for c in selected:
        receipt=products['receipts'].get(c.node_id)
        if receipt is None or receipt.operational_status is not OperationalStatus.SUCCEEDED:continue
        kind=BoundaryAssessment if c.phase=='assess' else BoundaryForecast
        value=products['records'].get(c.node_id,{}).get(c.node_id+'.product')
        if type(value) is not kind or value.config!=c or (receipt.run_id,receipt.task_id)!=(plan.source_plan.object_id,c.node_id):
            raise PermissionError('boundary read substitutes a producing result')
        value.__post_init__()
        found[c.phase]=value
    if 'assess' not in found:return {**base,'scientific_completion':'INCOMPLETE','completed_operations':len(found)}
    assessment=found['assess']
    if 'predict' not in found or assessment.forecast!=found['predict'].identity:raise PermissionError('boundary read loses its original issued forecast')
    return {**base,'scientific_completion':'COMPLETED','completed_operations':len(found),
        'forecast':assessment.forecast.to_document(),'assessment':assessment.identity.to_document(),
        'source_sha256':evidence.original_source_sha256,'findings':[{'unit_id':r.unit_id,**decoded(r.finding_json)} for r in assessment.rows]}


def main():
    from empirical_lawhood.api.investigations import create_investigation_service,create_local_workspace,prepare_investigation
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('prepare','run','read','recover'))
    parser.add_argument('--workspace',required=True,type=Path)
    parser.add_argument('--definition',type=Path)
    parser.add_argument('--project-root',type=Path,default=Path(__file__).resolve().parents[3])
    parser.add_argument('--workers',type=int,default=1)
    args=parser.parse_args()
    workspace=args.workspace.absolute()
    profile=workspace/'operator-storage.json'
    if args.operation=='prepare' and not profile.exists():create_local_workspace(workspace,project_root=args.project_root,maximum_parallel_tasks=args.workers)
    service=create_investigation_service(project_root=args.project_root,operator_profile=profile)
    inputs=workspace/'artifacts'/'inputs';authored=workspace/'artifacts'/'investigation'
    if args.operation=='prepare':
        if args.definition is None:parser.error('prepare requires --definition')
        create_inputs(definition_path=args.definition,project_root=args.project_root,output_directory=inputs)
        prep=prepare_investigation(service,specification_path=inputs/'specification.json',source_selection_path=inputs/'sources.json',environment_id=NAMESPACE)
        if not prep.executable:raise ValueError(str(prep.dependencies))
        service.author(preparation=prep,output_dir=authored)
        print(authored)
    elif args.operation=='read':print(json.dumps(service.read(directory=authored),sort_keys=True,default=str))
    else:
        result=(service.run if args.operation=='run' else service.recover)(directory=authored,maximum_parallel_tasks=args.workers)
        print(json.dumps(result,sort_keys=True,default=str))
        if (result.get('scientific_result') or {}).get('scientific_completion')!='COMPLETED':raise SystemExit(1)


if __name__=='__main__':main()
