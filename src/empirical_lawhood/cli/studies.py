# SPDX-License-Identifier: MPL-2.0
"""Present source-dependent studies through one installed command and named input specifications."""
from importlib import import_module
import json
from pathlib import Path
from typing import Annotated

import typer

from empirical_lawhood.api.study_requests import DescribeStudy, StudyDescription, StudyRequest, ValidatedStudyRequest


# Only the selected owner is imported. Native runtimes and historical inputs are optional.
STUDIES = {
    "experiment.names": (
        "Find a public experiment name or issue a citation for an original run record.",
        "empirical_lawhood.cli.study_commands.experiment_names:main",
    ),
    "battery.continuation": (
        "Continue a selected battery programme from its original source preflight.",
        "empirical_lawhood.api.applied_programmes.battery:continuation",
    ),
    "rubisco.continuation": (
        "Continue a selected rubisco programme from its original source preflight.",
        "empirical_lawhood.api.applied_programmes.rubisco:continuation",
    ),
    "battery.precision": (
        "Assess a precision question from an actual failed procedure.",
        "empirical_lawhood.api.applied_programmes.battery_precision:main",
    ),
    "battery.refined": (
        "Operate a receipt-ordered battery inquiry.",
        "empirical_lawhood.api.applied_programmes.battery_refined:main",
    ),
    "response.historical": (
        "Recreate the selected historical response conditions or reduce their retained observations.",
        "empirical_lawhood.cli.study_commands.historical_response:main",
    ),
    "joint-description.families": (
        "Author and operate an R-series family from its editable recipe.",
        "empirical_lawhood.cli.study_commands.joint_description:main",
    ),
    "matrix.closed-reduction": (
        "Recompute an interrupted reduction from its complete original acquisition.",
        "empirical_lawhood.cli.study_commands.matrix_reproduction:closed_reduction",
    ),
    "matrix.classical": (
        "Operate a classical matrix series from its scientific definition.",
        "empirical_lawhood.cli.study_commands.matrix_classical:main",
    ),
    "matrix.model-free": (
        "Operate the selected model-free matrix programme.",
        "empirical_lawhood.cli.study_commands.matrix_model_free:main",
    ),
    "matrix.preparation-reuse": (
        "Reproduce R23–R27 from their released operands or acquire a selected native cohort.",
        "empirical_lawhood.cli.study_commands.matrix_reproduction:reproduce",
    ),
    "matrix.producer-replay": (
        "Replay an original R25 or R26 using its authenticated producer checkout.",
        "empirical_lawhood.cli.study_commands.matrix_reproduction:replay",
    ),
    "matrix.receivers": (
        "Bind a receiver definition to its original instrument.",
        "empirical_lawhood.cli.study_commands.matrix_receivers:main",
    ),
    "rubisco.backbone": (
        "Assess the KCX neighbourhood against its native observations.",
        "empirical_lawhood.cli.study_commands.rubisco_geometry:backbone",
    ),
    "rubisco.construction": (
        "Select a molecular construction using its declared request and storage profile.",
        "empirical_lawhood.cli.study_commands.rubisco_geometry:construction",
    ),
    "rubisco.crystal-sites": (
        "Select inherited crystal coordinates from a bound observation.",
        "empirical_lawhood.cli.study_commands.rubisco_geometry:crystal_sites",
    ),
    "rubisco.forecast": (
        "Prepare Rubisco material, acquire the Val1 pilot or inspect a selected native forecast.",
        "empirical_lawhood.cli.study_commands.rubisco_forecast:prepare",
    ),
    "rubisco.forecast-returns": (
        "Read all selected geometry and startup returns.",
        "empirical_lawhood.cli.study_commands.rubisco_forecast:read",
    ),
    "rubisco.foundations": (
        "Compose molecular inputs or assess their selected native returns.",
        "empirical_lawhood.api.domain_composition.rubisco_foundations.commands:main",
    ),
    "rubisco.frontier": (
        "Author and read the single-edit portfolio through the recursive service.",
        "empirical_lawhood.api.domain_composition.rubisco_response.frontier:main",
    ),
    "rubisco.geometry": (
        "Export, validate or assess molecular geometry.",
        "empirical_lawhood.cli.study_commands.rubisco_geometry:validation",
    ),
    "rubisco.in-silico": (
        "Operate a selected in-silico question from its source preflight.",
        "empirical_lawhood.api.applied_programmes.rubisco_insilico:main",
    ),
    "rubisco.model-preparation": (
        "Prepare a molecular roster from the two selected parents.",
        "empirical_lawhood.api.applied_programmes.rubisco_model:main",
    ),
    "rubisco.mutants": (
        "Read or operate the selected retrospective mutant comparison.",
        "empirical_lawhood.api.rubisco_comparisons.selection:main",
    ),
    "rubisco.nomination": (
        "Prepare a nomination from an authenticated historical outcome.",
        "empirical_lawhood.api.applied_programmes.rubisco_nomination:main",
    ),
    "rubisco.nomination-return": (
        "Finish a previously successful nomination operation.",
        "empirical_lawhood.api.applied_programmes.rubisco_nomination_return:main",
    ),
    "rubisco.oxygen": (
        "Join published gas and product measurements to their original recursive sources.",
        "empirical_lawhood.api.domain_composition.rubisco_response.published_oxygen:main",
    ),
    "rubisco.preparation": (
        "Prepare a response stage from an application context and request.",
        "empirical_lawhood.api.domain_composition.rubisco_response.preparation_operations:main",
    ),
    "rubisco.transfer": (
        "Measure transfer on held-out protein backgrounds.",
        "empirical_lawhood.cli.study_commands.rubisco_forecast:transfer",
    ),
    "service.comparison": (
        "Prepare, operate or read the registered equal-service comparison.",
        "empirical_lawhood.api.equal_service:main",
    ),
    "service.portfolio": (
        "Operate or verify the complete source-bound archive portfolio.",
        "empirical_lawhood.api.archive_portfolio:main",
    ),
    "service.receivers": (
        "Pack, operate or verify the two selected archive receivers.",
        "empirical_lawhood.api.archive_services:main",
    ),
}


def study(
    ctx: typer.Context,
    workflow: Annotated[str | None, typer.Argument(help="Study ID from --list.")] = None,
    spec: Annotated[Path | None, typer.Option("--spec", help="Versioned JSON request with workflow and named inputs.")] = None,
    list_studies: Annotated[bool, typer.Option("--list", help="List supported studies without opening inputs.")] = False,
    describe: Annotated[str | None, typer.Option("--describe", help="Show the selected study's operand contract.")] = None,
    validate: Annotated[bool, typer.Option("--validate-spec", help="Validate request fields without entering the operation.")] = False,
):
    """Operate a registered study from a specification or inspect its declared inputs."""
    if sum((workflow is not None, spec is not None, list_studies, describe is not None)) != 1:
        raise typer.BadParameter("Select a workflow, --spec, --describe or --list.")
    if validate and spec is None:
        raise typer.BadParameter("--validate-spec requires --spec.")
    if workflow is None and ctx.args:
        raise typer.BadParameter("Additional operands require an explicit workflow.")
    if list_studies:
        for name, (description, _) in sorted(STUDIES.items()):
            typer.echo(f"{name}  {description}")
        return
    if spec is not None:
        try:
            selection = StudyRequest.load(spec, validate_only=validate)
        except (OSError, ValueError) as error:
            raise typer.BadParameter(str(error)) from error
        name = selection.workflow
    else:
        name = describe or workflow
        selection = DescribeStudy() if describe else list(ctx.args)
    if name not in STUDIES:
        raise typer.BadParameter(f"Unknown study {name!r}. Use --list.")
    try:
        module, function = STUDIES[name][1].split(":")
        result = getattr(import_module(module), function)(selection)
    except StudyDescription as description:
        typer.echo(json.dumps({"workflow": name, "inputs": description.fields}, indent=2))
        return
    except ValidatedStudyRequest:
        typer.echo(json.dumps({"workflow": name, "inputs": "VALID", "executed": False}))
        return
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error
    if isinstance(result, int) and result:
        raise typer.Exit(result)
